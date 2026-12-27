# arcade-controller-mapper
Configurable Python utility for mapping USB controller inputs to keyboard and mouse actions.

Arcade Controller Mapper
A configurable Python utility that translates USB arcade controller inputs into keyboard and mouse actions.

Features
- Event-driven controller input processing
- Configurable keyboard and mouse mappings
- Multiple actions per controller button
- Controller connection and disconnection detection
- Configuration validation and timestamped logging
- Emergency-stop functionality
Technologies

Python, Pygame, PyAutoGUI

Installation
pip install -r requirements.txt


Usage

Connect a USB controller, customize button_config.txt, and run:
python arcade_controller_mapper.py


Example Configuration
BUTTON 11 KEY a
BUTTON 7 KEY d
BUTTON 8 CLICK 225 69


Mouse coordinates and button numbers depend on your display and controller configuration. Move the mouse to the top-left corner to trigger the PyAutoGUI fail-safe during automation.

Author

Justin Molnar
