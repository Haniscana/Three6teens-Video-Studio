from setuptools import setup, find_packages

setup(
    name="john-video-package",
    version="2.0.0",
    packages=find_packages(),
    install_requires=[
        "opencv-python>=4.5.0",
        "numpy>=1.21.0",
        "pydub>=0.25.1",
        "edge-tts>=6.1.0",
        "gtts>=2.3.0",
        "openai>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
        ],
    },
    include_package_data=True,
)

entry_points={
    'console_scripts': [
    ],
},