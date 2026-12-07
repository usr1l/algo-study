"""Python class interfaces, independent of the judge's JSON fixture format."""
import ast


ADAPTERS = {'call', 'mutate', 'list-array', 'ancestor', 'cycle', 'graph', 'random-list',
            'string-codec', 'tree-codec', 'trie', 'dictionary', 'twitter', 'squares',
            'median', 'kth-largest', 'lru', 'min-stack', 'time-map', 'character-grid', 'intervals'}


def from_problem(problem):
    def annotation(kind):
        if kind.endswith('[]'):
            return 'List[' + annotation(kind[:-2]) + ']'
        if kind in ('TreeNode', 'ListNode'):
            return 'Optional[' + kind + ']'
        return {'long': 'int', 'double': 'float', 'boolean': 'bool', 'string': 'str'}.get(kind, kind)
    args = ', '.join(['self', *(p['name'] + ': ' + annotation(p['type']) for p in problem['parameters'])])
    return {'class': 'Solution', 'adapter': 'call',
            'methods': [f"def {problem['entrypoint']}({args}) -> {annotation(problem['returns'])}:"]}


def starter(interface):
    methods = '\n\n'.join('    ' + signature + '\n        pass' for signature in interface['methods'])
    return 'class ' + interface['class'] + ':\n' + methods + '\n'


def validate(interface):
    if not isinstance(interface, dict) or interface.get('adapter') not in ADAPTERS:
        raise ValueError('Invalid Python interface adapter.')
    if not isinstance(interface.get('class'), str) or not interface['class'].isidentifier():
        raise ValueError('Invalid Python interface class.')
    for field in ('source', 'statement', 'fixture_note'):
        if field in interface and not isinstance(interface[field], str):
            raise ValueError(f'Python interface {field} must be text.')
    methods = interface.get('methods')
    if not isinstance(methods, list) or not methods or not all(isinstance(s, str) and '\n' not in s for s in methods):
        raise ValueError('Python interface needs single-line method signatures.')
    try:
        tree = ast.parse(starter(interface))
    except SyntaxError as error:
        raise ValueError('Invalid Python method signature.') from error
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.ClassDef):
        raise ValueError('Invalid Python interface class.')
    seen = set()
    for method in tree.body[0].body:
        if not isinstance(method, ast.FunctionDef) or method.decorator_list or method.name in seen:
            raise ValueError('Invalid Python interface method.')
        if not method.args.args or method.args.args[0].arg != 'self':
            raise ValueError('Python interface methods require self.')
        if len(method.body) != 1 or not isinstance(method.body[0], ast.Pass):
            raise ValueError('Python interface contains more than method signatures.')
        if method.args.defaults or any(value is not None for value in method.args.kw_defaults):
            raise ValueError('Python interface signatures cannot execute default expressions.')
        seen.add(method.name)


def method_name(interface):
    return interface['methods'][0].split('(', 1)[0].removeprefix('def ')


def argument_names(interface):
    method = ast.parse(interface['methods'][0] + '\n    pass').body[0]
    return [arg.arg for arg in method.args.args[1:]]
