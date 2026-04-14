import logging
import numpy as np
import re
import pytesseract
from pytesseract import Output
from collections import defaultdict
import os

from PIL import Image
from typing import Any, Dict, List, Optional, Union, Tuple

from agent_core.lmms.session import LMMSession
from agent_core.observer.runtime import RuntimeInfo
from agent_core.agents.system_prompts import SYSTEM_PROMPTS

# Configure tesseract path for Windows if it exists in the default installation directory
if os.name == 'nt':
    tesseract_paths = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        os.path.expanduser(r'~\AppData\Local\Tesseract-OCR\tesseract.exe')
    ]
    for path in tesseract_paths:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            break

from agent_core.lmms.session import LMMSession
from agent_core.observer.runtime import RuntimeInfo

logger = logging.getLogger(__name__)

class GroundingAgent():
    def __init__(self, runtime_info: RuntimeInfo, engine_params: dict, screen_width: int = 1920, screen_height: int = 1080):
        self.runtime_info = runtime_info

        self.engine_params = engine_params
        self.engine = LMMSession(name="grounding", engine_params=engine_params, system_prompt="You are a helpful assistant.")
        self.text_span_engine = LMMSession(name="TextSpanAgent", engine_params=engine_params, system_prompt=SYSTEM_PROMPTS.PHRASE_TO_WORD_COORDS_PROMPT)
        self.color_engine = LMMSession(name="ColorAgent", engine_params=engine_params, system_prompt=SYSTEM_PROMPTS.COLOR_TO_HEX_PROMPT)

        self.grounding_width = engine_params.get('grounding_width', 1000)
        self.grounding_height = engine_params.get('grounding_height', 1000)

        self.screen_width = screen_width
        self.screen_height = screen_height

    # Generate the center coordinates of the target element via LMM
    def _generate_coordinate_by_lmm(self, query: str, screenshot_path: str, pre_query_result: str = None) -> List[int]:
        is_first_query = True

        if pre_query_result:
            self.engine.add_message(
                role="assistant",
                text_content=pre_query_result
            )
            is_first_query = False
        
        max_try_times = 3 if is_first_query else 1
        for i in range(max_try_times):
            self.engine.add_message(
                role="user",
                text_content=query,
                image_content=screenshot_path
            )
            response, thinking, usage = self.engine.call_lmm(runtime_info=self.runtime_info)
            logger.info(f"Grounding Response: {response}")

            numericals = re.findall(r"\d+", response)
            if len(numericals) >= 2:
                return [int(numericals[0]), int(numericals[1])]
            else:
                logger.warning(f"Grounding Response format error, try again {i + 1}/{max_try_times}: {response}")
                self.engine.reset()
                query += '\nOutput must be in the format <point>x y</point>'
        
        assert False, f"Grounding Response format error: {response}"

    # Coordinates returned by the LMM are usually scaled to a specified range (e.g., 1000x1000); they need to be rescaled to the image's actual size.
    def _rescale_coordinate_to_imagesize(self, coordinate: List[int], img_width: int, img_height: int) -> List[int]:
        if img_width < self.grounding_width and img_height < self.grounding_height:
            return coordinate
        return [
            round(coordinate[0] * img_width / self.grounding_width),
            round(coordinate[1] * img_height / self.grounding_height)
        ]

    # Calls pytesseract to generate word level bounding boxes for text grounding
    def get_ocr_elements(self, screenshot_path: str) -> Tuple[str, List]:
        image = Image.open(screenshot_path)
        image_data = pytesseract.image_to_data(image, output_type=Output.DICT)

        # Clean text by removing leading and trailing spaces and non-alphabetical characters, but keeping punctuation
        for i, word in enumerate(image_data["text"]):
            image_data["text"][i] = re.sub(
                r"^[^a-zA-Z\s.,!?;:\-\+]+|[^a-zA-Z\s.,!?;:\-\+]+$", "", word
            )

        ocr_elements = []
        ocr_table = "Text Table:\nWord id\tText\n"
        # Obtain the <id, text, group number, word number> for each valid element
        grouping_map = defaultdict(list)
        ocr_id = 0
        for i in range(len(image_data["text"])):
            block_num = image_data["block_num"][i]
            if image_data["text"][i]:
                grouping_map[block_num].append(image_data["text"][i])
                ocr_table += f"{ocr_id}\t{image_data['text'][i]}\n"
                ocr_elements.append(
                    {
                        "id": ocr_id,
                        "text": image_data["text"][i],
                        "group_num": block_num,
                        "word_num": len(grouping_map[block_num]),
                        "left": image_data["left"][i],
                        "top": image_data["top"][i],
                        "width": image_data["width"][i],
                        "height": image_data["height"][i],
                    }
                )
                ocr_id += 1

        return ocr_table, ocr_elements

    # Given the state and worker's text phrase, generate the coords of the first/last word in the phrase
    def get_text_span_coords(self, phrase: str, screenshot_path: str, alignment: str = "", ocr_table: str = None, ocr_elements: List[Dict] = None) -> List[int]:

        if ocr_table is None or ocr_elements is None:
            ocr_table, ocr_elements = self.get_ocr_elements(screenshot_path)

        alignment_prompt = ""
        if alignment == "start":
            alignment_prompt = "**Important**: Output the word id of the FIRST word in the provided phrase.\n"
        elif alignment == "end":
            alignment_prompt = "**Important**: Output the word id of the LAST word in the provided phrase.\n"

        # Load LLM prompt
        self.text_span_engine.reset()
        
        prompt_content = alignment_prompt + "Phrase: " + phrase + "\n" + ocr_table
            
        self.text_span_engine.add_message(
            role="user",
            text_content=prompt_content
        )
        self.text_span_engine.add_message(
            role="user",
            text_content="Screenshot:\n",
            image_content=screenshot_path
        )

        # Obtain the target element
        response, thinking, usage = self.text_span_engine.call_lmm(runtime_info=self.runtime_info)
        logger.info(f"Text Span Thinking: {thinking}")
        logger.info(f"Text Span Response: {response}")

        numericals = re.findall(r"\d+", response)
        if len(numericals) > 0:
            text_id = int(numericals[-1])
        else:
            text_id = 0
        elem = ocr_elements[text_id]
        logger.info(f"Text Span Element: {elem}, text_id: {text_id}, alignment: {alignment}")

        # Compute the element coordinates
        if alignment == "start":
            coords = [elem["left"], elem["top"] + (elem["height"] // 2)]
        elif alignment == "end":
            coords = [elem["left"] + elem["width"], elem["top"] + (elem["height"] // 2)]
        else:
            coords = [
                elem["left"] + (elem["width"] // 2),
                elem["top"] + (elem["height"] // 2),
            ]
        logger.info(f"Text Span Coordinate: {coords}")
        return coords
    
    def get_area_coordinate(self, area_description: str, screenshot_path: str) -> List[int]:
        self.engine.reset()
        query = f"Query:{area_description}\nOutput the top-left and bottom-right coordinates of the bounding box for this area in your response. The format must contain four numbers [x1, y1, x2, y2].\n"
        
        self.engine.add_message(
            role="user",
            text_content=query,
            image_content=screenshot_path
        )
        response, thinking, usage = self.engine.call_lmm(runtime_info=self.runtime_info)
        logger.info(f"Area Coordinate Thinking: {thinking}")
        logger.info(f"Area Coordinate Response: {response}")

        numericals = re.findall(r"\d+", response)
        assert len(numericals) >= 4, f"Failed to extract 4 coordinates from response: {response}"

        area_coords = [int(numericals[0]), int(numericals[1]), int(numericals[2]), int(numericals[3])]
        
        # Rescale coordinates
        img = Image.open(screenshot_path)
        img_width, img_height = img.size
        
        point1 = self._rescale_coordinate_to_imagesize([area_coords[0], area_coords[1]], img_width, img_height)
        point2 = self._rescale_coordinate_to_imagesize([area_coords[2], area_coords[3]], img_width, img_height)
        logger.info(f"Area coordinate: {point1}, {point2}")
        
        scaled_coords = [point1[0], point1[1], point2[0], point2[1]]
        
        # Ensures coordinates are within image bounds
        scaled_coords[0] = max(0, min(scaled_coords[0], img_width))
        scaled_coords[1] = max(0, min(scaled_coords[1], img_height))
        scaled_coords[2] = max(0, min(scaled_coords[2], img_width))
        scaled_coords[3] = max(0, min(scaled_coords[3], img_height))
        
        logger.info(f"Area coordinate: {scaled_coords}, llm-return: {area_coords}")
        return scaled_coords

    def get_element_coordinate(self, element_description: str, screenshot_path: str) -> List[int]:
        self.engine.reset()
        first_query = f"Query:{element_description}\nOutput only the coordinate of one point in your response.\n"

        coordinate = self._generate_coordinate_by_lmm(first_query, screenshot_path)
        x, y = self._rescale_coordinate_to_imagesize(coordinate, self.screen_width, self.screen_height)
        logger.info(f"Element coordinate: ({x}, {y}), llm-return: {coordinate}, screen-size: {self.screen_width}x{self.screen_height}, normalized-size: {self.grounding_width}x{self.grounding_height}")
        pre_coordinate_result = f"Previous coordinate: ({x}, {y})"
        
        # To improve coordinate accuracy, recapturing coordinates after cropping a local region of the image
        import os
        from PIL import Image, ImageDraw
        
        img = Image.open(screenshot_path)
        width, height = img.size
        
        crop_w, crop_h = 400, 300
        left = max(0, x - crop_w // 2)
        top = max(0, y - crop_h // 2)
        right = min(width, left + crop_w)
        bottom = min(height, top + crop_h)
        
        # Ensure crop size is 400x300 where boundaries allow
        if right - left < crop_w:
            left = max(0, right - crop_w)
        if bottom - top < crop_h:
            top = max(0, bottom - crop_h)
            
        cropped_img = img.crop((left, top, right, bottom))
        
        base, ext = os.path.splitext(screenshot_path)
        crop_path = f"{base}_crop{ext}"
        cropped_img.save(crop_path)
        
        # Get coordinates from the sub-image again
        try:
            # second_query = f"To improve coordinate accuracy, I have cropped a sub-region from the original image. The cropping boundaries (in pixels) are: Left: {left}, Top: {top}, Right: {right}, Bottom: {bottom}. Please focus your analysis on the sub-region.\nQuery:{element_description}\nOutput only the coordinate of one point on the new image in your response, Return 'None' if it cannot be determined.\n"
            second_query = f"I have cropped the original image centered around the target object. The cropping boundaries (in pixels) are: Left: {left}, Top: {top}, Right: {right}, Bottom: {bottom}. Please determine if the queried target appears near the center of this new image and provide its specific coordinates within this sub-region.\nQuery:{element_description}\nOutput only the coordinate of one point on the new image in your response, Return 'None' if it cannot be determined.\n"
            crop_coordinate = self._generate_coordinate_by_lmm(second_query, crop_path, pre_coordinate_result)
            crop_x, crop_y = self._rescale_coordinate_to_imagesize(crop_coordinate, crop_w, crop_h)
            if crop_x > crop_w or crop_y > crop_h:
                raise Exception(f"Crop coordinate is out of bounds, crop_x: {crop_x}, crop_y: {crop_y}, crop_w: {crop_w}, crop_h: {crop_h}")

            # Finally, map the sub-image coordinates back to the main image
            final_x = int(left + crop_x)
            final_y = int(top + crop_y)

            # If the offset is too large, revert to the previous coordinates
            if abs(final_x - x) > 40 or abs(final_y - y) > 40:
                logger.warning(f"Coordinate offset too large: ({final_x}, {final_y}) vs ({x}, {y}), fall back to original.")
                final_x, final_y = x, y
            
            logger.info(f"Re-Element coordinate: ({final_x}, {final_y}), crop-coordinates: ({crop_x}, {crop_y}), crop llm-return: {crop_coordinate}, crop-size: {crop_w}x{crop_h}, normalized-size: {self.grounding_width}x{self.grounding_height}")
        except Exception as e:
            logger.error(f"Failed to get element coordinate: {e}")
            final_x = x
            final_y = y
        
        # Draw a red dot with a 5px radius at this coordinate on the image
        draw = ImageDraw.Draw(img)
        r = 5
        draw.ellipse([final_x - r, final_y - r, final_x + r, final_y + r], fill="red")
        
        # Save the marked image with a '_mark' suffix at the original path
        mark_path = f"{base}_mark{ext}"
        img.save(mark_path)
        
        return [final_x, final_y]
    
    # Retrieve color code via LMM
    def get_color_hex(self, color_description: str, target_app: str = None):
        self.color_engine.reset()

        query = f"Color: {color_description}"
        if target_app:
            query += f"\nTarget App: {target_app}"

        self.color_engine.add_message(
            role="user",
            text_content=query
        )
        response, thinking, usage = self.color_engine.call_lmm(runtime_info=self.runtime_info)
        logger.info(f"Color Response: {response}, thinking: {thinking}")

        # Parse code from results: #RRGGBB
        color_code = re.search(r"(#[0-9a-fA-F]{6})", response)
        if color_code:
            return color_code.group(1)
        else:
            raise Exception(f"Failed to parse color code from response: {response}")

    def get_token_usage(self) -> dict:
        merged_usage = {}
        for session in [self.engine, self.text_span_engine]:
            if session:
                s_u = session.get_token_usage()
                for model, usage in s_u.items():
                    if model not in merged_usage:
                        merged_usage[model] = {
                            "input_tokens": 0, "output_tokens": 0,
                            "cached_input_tokens": 0, "cache_creation_input_tokens": 0,
                            "reasoning_tokens": 0
                        }
                    for k, v in usage.items():
                        merged_usage[model][k] += v
        return merged_usage

if __name__ == "__main__":
    grounding_agent = GroundingAgent({"model": "qwen3-vl-8b"})
    coordinate = grounding_agent.get_element_coordinate("the search bar", "D:\\test\\step0.jpg")
    print(coordinate)