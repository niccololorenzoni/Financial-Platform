"""
User interface (Dash). Shows data; does not compute or download anything.
Gets data only through src/data/service.py and results through src/analytics/.
"""

#Its job is to make the ui folder a Python package, so we can write imports like from src.ui.app import create_app. 

#The docstring documents the rule of this layer: the user interface only shows data, it never computes or downloads anything.