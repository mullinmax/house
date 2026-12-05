"""Read ascii OpenFOAM internal fields with numpy."""
import re, numpy as np
def read_internal(path, n=None):
    t = open(path).read()
    m = re.search(r'internalField\s+uniform\s+(\(([^)]*)\)|[-\d.eE+]+)', t)
    m2 = re.search(r'internalField\s+nonuniform\s+List<(\w+)>\s*(\d+)\s*\(', t)
    if m2:
        k = int(m2.group(2)); body = t[m2.end():]
        if m2.group(1) == 'vector':
            end = body.index('\n)')
            a = np.array(body[:end].replace('(', ' ').replace(')', ' ').split(), float).reshape(-1, 3)
        else:
            end = body.index(')')
            a = np.array(body[:end].split(), float)
        assert len(a) == k
        return a
    if m:
        if m.group(2) is not None:
            return np.tile(np.array(m.group(2).split(), float), (n, 1))
        return np.full(n, float(m.group(1)))
    raise ValueError(path)
