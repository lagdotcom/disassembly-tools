Labels = dict[int, str]


def rebase_labels(labels: Labels, base: int, size: int):
    return {base + (offset % size): name for offset, name in labels.items()}
