from collections import defaultdict

from django.core.exceptions import ValidationError

from cost_control.models import CostCode


def validate_cost_code_parent(*, instance, parent, organization):
    if parent is None:
        return
    if parent.organization_id != organization.pk:
        raise ValidationError(
            {"parent": "Parent cost code must belong to your organization."}
        )
    if instance.pk and parent.pk == instance.pk:
        raise ValidationError(
            {"parent": "A cost code cannot be its own parent."}
        )

    visited = {instance.pk} if instance.pk else set()
    current_id = parent.pk
    while current_id:
        if current_id in visited:
            raise ValidationError(
                {"parent": "This parent would create a cost-code cycle."}
            )
        visited.add(current_id)
        current = (
            CostCode.objects.for_org(organization)
            .only("id", "parent_id")
            .filter(pk=current_id)
            .first()
        )
        if current is None:
            raise ValidationError(
                {
                    "parent": (
                        "Parent cost code must belong to your organization."
                    )
                }
            )
        current_id = current.parent_id


def build_hierarchy(serialized_rows):
    """Build a tree exclusively from an already tenant-scoped flat result."""

    nodes = {}
    children = defaultdict(list)
    for raw_row in serialized_rows:
        row = dict(raw_row)
        row["id"] = str(row["id"])
        parent = row.get("parent")
        row["parent"] = str(parent) if parent else None
        row["children"] = []
        nodes[row["id"]] = row
        children[row["parent"]].append(row["id"])

    state = {}

    def visit(node_id):
        marker = state.get(node_id)
        if marker == "visiting":
            raise ValidationError(
                {"parent": "The cost-code hierarchy contains a cycle."}
            )
        if marker == "visited":
            return nodes[node_id]
        state[node_id] = "visiting"
        node = nodes[node_id]
        node["children"] = [
            visit(child_id)
            for child_id in children.get(node_id, ())
            if child_id in nodes
        ]
        state[node_id] = "visited"
        return node

    root_ids = [
        node_id
        for node_id, node in nodes.items()
        if not node["parent"] or node["parent"] not in nodes
    ]
    roots = [visit(node_id) for node_id in root_ids]
    for node_id in nodes:
        if state.get(node_id) != "visited":
            roots.append(visit(node_id))
    return roots
