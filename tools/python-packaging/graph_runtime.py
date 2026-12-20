"""Undirected weighted graphs with MATLAB edge ordering."""
import numpy as np
from matlab_values import NumericalError


def graph(source, destination, weights, count):
    edges = np.sort(np.column_stack((np.ravel(source), np.ravel(destination))), axis=1)
    if np.any((edges < 1) | (edges > count) | (edges != np.floor(edges))):
        raise NumericalError("Invalid graph vertex")
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    result = {"Edges": {"EndNodes": edges[order]}, "NodeCount": int(count)}
    if np.size(weights):
        result["Edges"]["Weight"] = np.ravel(weights)[order, None]
    return result


def connected_components(g):
    parent = list(range(g["NodeCount"]))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for left, right in g["Edges"]["EndNodes"].astype(int) - 1:
        a, b = root(left), root(right)
        parent[max(a, b)] = min(a, b)
    labels = {}
    return np.array([[labels.setdefault(root(i), len(labels) + 1) for i in range(len(parent))]], dtype=float)


def numedges(g):
    return len(g["Edges"]["EndNodes"])


def biconncomp(g):
    """Iterative low-link traversal. Each bridge forms its own edge block."""
    adjacency = [[] for _ in range(g["NodeCount"])]
    labels = np.zeros(numedges(g), dtype=int)
    clock = block = 0
    for e, (u, v) in enumerate(g["Edges"]["EndNodes"].astype(int) - 1):
        if u == v:
            block += 1
            labels[e] = block
        else:
            adjacency[u].append((v, e))
            adjacency[v].append((u, e))
    seen = np.zeros(len(adjacency), dtype=int)
    low = seen.copy()
    pending = []
    for root in range(len(adjacency)):
        if seen[root]:
            continue
        clock += 1
        low[root] = seen[root] = clock
        stack = [(root, -1, iter(adjacency[root]))]
        while stack:
            u, parent_edge, children = stack[-1]
            child = next(children, None)
            if child is None:
                stack.pop()
                if stack:
                    parent = stack[-1][0]
                    low[parent] = min(low[parent], low[u])
                    if low[u] >= seen[parent]:
                        block += 1
                        while True:
                            e = pending.pop()
                            labels[e] = block
                            if e == parent_edge:
                                break
                continue
            v, e = child
            if e == parent_edge:
                continue
            if not seen[v]:
                pending.append(e)
                clock += 1
                low[v] = seen[v] = clock
                stack.append((v, e, iter(adjacency[v])))
            elif seen[v] < seen[u]:
                pending.append(e)
                low[u] = min(low[u], seen[v])
    return labels
