import codecs
import os.path

from setuptools import setup, find_packages


def read(rel_path):
    here = os.path.abspath(os.path.dirname(__file__))
    with codecs.open(os.path.join(here, rel_path), "r") as fp:
        return fp.read()


def get_version(rel_path):
    for line in read(rel_path).splitlines():
        if line.startswith("__version__"):
            delim = '"' if '"' in line else "'"
            return line.split(delim)[1]
    else:
        raise RuntimeError("Unable to find version string.")


setup(
    name="NovaDes",
    version=get_version("novades/_version.py"),
    packages=find_packages(),
    package_data={
        "novades": [
            "assets/fonts/*.ttf",
            "assets/fonts/OFL.txt",
            "assets/fea/*.json",
            "assets/plugins/*/plugin.json",
            "assets/plugins/robot-simulation/*",
        ]
    },
    entry_points={
        "gui_scripts": [
            "NovaDes = novades.__main__:main",
            "novades = novades.__main__:main",
            "cq-editor = novades.__main__:main",
            "CQ-editor = novades.__main__:main",
        ]
    },
)
