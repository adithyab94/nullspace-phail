"""One server, two models: each session goes to the model trained for the environment it comes from.

The observation's ``descriptor`` names its embodiment (``remote.molmo_spaces.droid``, ``remote.robolab.droid``; the
real Franka sends an empty one). A session whose first descriptor starts with a routed prefix goes to that route's
model, and every other session goes to the default: the general model, which also serves the real robot.
"""

from positronic.vendors.router.model import Route, RoutedModel

__all__ = ['Route', 'RoutedModel']
