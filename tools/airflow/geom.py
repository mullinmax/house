"""Ceiling shapes (house.json ceiling.vault drywall planes), model feet, y south."""
import numpy as np
ROOF = lambda y: 9.1624 + 0.31834 * (np.asarray(y, float) - 0.5417)      # north vault, rises to the clerestory wall
ROOFS = lambda y: 13.7971 - (np.asarray(y, float) - 35.1577) / 6.0       # south vault (2:12), falls to the south wall
SLOPE = {'roof': 1.048, 'south': 1.014, 'both': 1.03}                    # sloped area over plan area (stair step mesh)


def ceil(top, y):
    """top: 'roof' (north vault), 'south' (south vault), 'both' (north vault north of the clerestory wall, south vault
    south of it), or a number (flat ceiling height, ft)."""
    y = np.asarray(y, float)
    if top == 'roof': return ROOF(y)
    if top == 'south': return ROOFS(y)
    if top == 'both': return np.where(y < 34.9, ROOF(y), ROOFS(y))
    return np.full(y.shape, float(top))
