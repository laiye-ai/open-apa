from setuptools import setup, find_packages
import os

def parse_requirements(filename):
    with open(filename, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f.readlines() if line.strip() and not line.startswith('#')]

setup(
    name='klick-it',
    version='0.1.0',
    description='A powerful, cross-platform computer-use AI agent system.',
    author='laiye-nlp-repos',
    packages=find_packages(include=['agent_core', 'agent_core.*']),
    install_requires=parse_requirements('requirements.txt'),
    python_requires='>=3.8',
    # 如果有静态资源或配置文件需要打包，启用打包数据
    package_data={
        'agent_core': ['conf/*.yaml'],
    },
    include_package_data=True,
)
