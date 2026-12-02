from collections import defaultdict, deque


def match_image_hashes(old_hashes, new_hashes):
    """Pair equal images in their original order, including duplicate content."""
    positions = defaultdict(deque)
    for index, value in enumerate(old_hashes):
        if value:
            positions[value].append(index)

    matched = []
    unmatched_new = []
    for index, value in enumerate(new_hashes):
        if value and positions[value]:
            matched.append((positions[value].popleft(), index))
        else:
            unmatched_new.append(index)

    unmatched_old = sorted(index for remaining in positions.values() for index in remaining)
    return matched, unmatched_old, unmatched_new
