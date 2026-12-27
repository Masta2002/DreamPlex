from re import search
from setuptools import setup
import setup_translate

pkg = 'Extensions.DreamPlex'
with open('DreamPlex/__init__.py', encoding='utf-8') as f:
    version = search(r'__version__ = "([^"]+)"', f.read()).group(1)  # The version is only kept there.

setup(name='enigma2-plugin-extensions-dreamplex',
       version=version,
       description="Plex client for Enigma2",
       package_dir={pkg: 'DreamPlex'},
       packages=[pkg],
       package_data={pkg: ['*.png', '*.svg', '*.xml', 'fonts/*.ttf', 'fonts/OFL.txt', 'skins/*/params', 'skins/*/*.xml', 'skins/*/*/*.png', 'skins/*/*/*.svg', 'skins/*/*/*.jpg', 'skins/*/*/*/*.png', 'skins/*/*/*/*.svg', 'skins/*/*/*/*.jpg', 'locale/*/LC_MESSAGES/*.mo']},
       cmdclass=setup_translate.cmdclass,  # for translation
      )
