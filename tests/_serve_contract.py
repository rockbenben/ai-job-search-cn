'''Structural assertions for dashboard write routes.'''
import ast


def route_uses_write_lock(source, route):
    '''Verify the route branch is inside a with _WRITE_LOCK block in do_POST.'''
    post, = (
        node for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef) and node.name == "do_POST"
    )
    parents = {
        child: parent
        for parent in ast.walk(post)
        for child in ast.iter_child_nodes(parent)
    }
    matching = []
    for node in ast.walk(post):
        if not isinstance(node, ast.If):
            continue
        match node.test:
            case ast.Compare(left=ast.Name(id="path"), ops=[ast.Eq()],
                             comparators=[ast.Constant(value=value)]) if value == route:
                matching.append(node)
    if len(matching) != 1:
        return False
    branch = matching[0]
    while branch in parents:
        parent = parents[branch]
        if isinstance(parent, ast.With) and branch in parent.body and any(
            isinstance(item.context_expr, ast.Name) and item.context_expr.id == "_WRITE_LOCK"
            for item in parent.items
        ):
            return True
        branch = parent
    return False
