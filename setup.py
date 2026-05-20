from setuptools import setup, find_packages
import os

def parse_requirements(filename):
    with open(filename, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f.readlines() if line.strip() and not line.startswith('#')]

setup(
    name='open-apa',
    version='0.1.0',
    description='Open Agentic Process Automation (Open APA): A practical and extensible framework for building computer use agents.',
    long_description=open('README.md', encoding='utf-8').read(),
    long_description_content_type='text/markdown',
    author='laiye-ai',
    url='https://github.com/laiye-ai/open-apa',
    license='MIT',
    packages=find_packages(include=['agent_core', 'agent_core.*']),
    install_requires=parse_requirements('requirements.txt'),
    python_requires='>=3.8',
    entry_points={
        'console_scripts': [
            'openapa = agent_core.cli.main:main',
        ],
    },
    classifiers=[
        'License :: OSI Approved :: MIT License',
        'Programming Language :: Python :: 3',
        'Programming Language :: Python :: 3.8',
        'Programming Language :: Python :: 3.9',
        'Programming Language :: Python :: 3.10',
        'Programming Language :: Python :: 3.11',
    ],
)
