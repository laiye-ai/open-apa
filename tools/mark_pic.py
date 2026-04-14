import os
from PIL import Image, ImageDraw

def mark_image(image_path, x1, y1, x2=None, y2=None, normalized=False, radius=5, box_width=3, output_path=None):
    if not os.path.exists(image_path):
        print(f"Error: Image '{image_path}' not found.")
        return

    try:
        img = Image.open(image_path).convert("RGB")
    except Exception as e:
        print(f"Error opening image: {e}")
        return

    width, height = img.size
    
    real_x1, real_y1 = x1, y1
    real_x2, real_y2 = x2, y2

    if normalized:
        real_x1 = (x1 / 1000.0) * width
        real_y1 = (y1 / 1000.0) * height
        if x2 is not None and y2 is not None:
            real_x2 = (x2 / 1000.0) * width
            real_y2 = (y2 / 1000.0) * height
            print(f"Converted normalized coordinates ({x1}, {y1}) - ({x2}, {y2}) to absolute ({real_x1}, {real_y1}) - ({real_x2}, {real_y2})")
        else:
            print(f"Converted normalized coordinates (1000x1000 system: {x1}, {y1}) to absolute ({real_x1}, {real_y1}) for image size {width}x{height}")

    draw = ImageDraw.Draw(img)
    if x2 is not None and y2 is not None:
        draw.rectangle([real_x1, real_y1, real_x2, real_y2], outline="red", width=box_width)
    else:
        # Draw the red dot
        left_up_point = (real_x1 - radius, real_y1 - radius)
        right_down_point = (real_x1 + radius, real_y1 + radius)
        draw.ellipse([left_up_point, right_down_point], fill="red", outline="red")

    if output_path:
        out_path = output_path
    else:
        base, ext = os.path.splitext(image_path)
        out_path = f"{base}_testmarked{ext}"

    try:
        img.save(out_path)
        print(f"Image saved to: {out_path}")
    except Exception as e:
        print(f"Error saving image: {e}")

if __name__ == "__main__":
    # === 参数配置区 ===
    IMAGE_PATH = r"d:\source_code\computer-use\klick.it\test_outputs\task-03\step_0.png"
    IMAGE_PATH = r"C:\Users\Moss\Desktop\step_5_20260321@224941.png"
    X1 = 1740
    Y1 = 364
    X2 = 2166  # 如果需要画框，请填入对应的 X2, 比如 300
    Y2 = 1323  # 如果需要画框，请填入对应的 Y2, 比如 250
    X2 = None # 如果需要画框，请填入对应的 X2, 比如 300
    Y2 = None  # 如果需要画框，请填入对应的 Y2, 比如 250
    IS_NORMALIZED = False  # 是否为归一化坐标
    DOT_RADIUS = 5        # 红点半径
    BOX_WIDTH = 3         # 框的线宽
    OUTPUT_FILE = None    # 指定输出路径，None 则自动生成
    # =================

    mark_image(
        image_path=IMAGE_PATH,
        x1=X1,
        y1=Y1,
        x2=X2,
        y2=Y2,
        normalized=IS_NORMALIZED,
        radius=DOT_RADIUS,
        box_width=BOX_WIDTH,
        output_path=OUTPUT_FILE
    )
