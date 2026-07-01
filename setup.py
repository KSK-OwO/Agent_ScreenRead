from setuptools import setup, find_packages

with open("readme.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="screenread",
    version="0.3.0",
    description="Local screen reading & input automation tool for AI agents",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/user/Agent_ScreenRead",
    license="MIT",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "mss>=9.0.1",
        "Pillow>=10.0.0",
        "opencv-python>=4.8.0",
        "pytesseract>=0.3.10",
        "rapidocr-onnxruntime>=1.3.0",
        "pyautogui>=0.9.54",
        "pynput>=1.7.6",
        "psutil>=5.9.0",
        "pydantic>=2.0.0",
        "fastapi>=0.100.0",
        "uvicorn[standard]>=0.23.0",
    ],
    entry_points={
        "console_scripts": [
            "screenread=screenread.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: Microsoft :: Windows",
    ],
)
