"""VNED 2 interpreter. Expressions use Python's syntax tree, never its evaluator."""
import argparse
import ast
import json
import math
import operator as op
from pathlib import Path
import random
import re
import sys
import zipfile

from packages import inspect_vfdn, pack, load_pack

VERSION = "2.0.0"
NAME = r"[A-Za-z_][A-Za-z_0-9]*"
BINARY = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
          ast.Mod: op.mod, ast.FloorDiv: op.floordiv, ast.Pow: op.pow}
COMPARE = {ast.Eq: op.eq, ast.NotEq: op.ne, ast.Lt: op.lt, ast.Gt: op.gt,
           ast.LtE: op.le, ast.GtE: op.ge, ast.In: lambda a,b: a in b,
           ast.NotIn: lambda a,b: a not in b}
UNARY = {ast.Not: op.not_, ast.USub: op.neg, ast.UAdd: op.pos}
BUILTINS = {
    'len': len, 'int': int, 'float': float, 'str': str, 'bool': bool, 'list': list,
    'abs': abs, 'round': round, 'sqrt': math.sqrt, 'min': min, 'max': max,
    'sum': sum, 'range': range, 'sorted': sorted, 'random': random.randint,
    'upper': str.upper, 'lower': str.lower, 'split': str.split, 'join': str.join,
    'keys': lambda d: list(d.keys()), 'json': json.dumps, 'parse': json.loads,
    'input': input, 'replace': str.replace, 'strip': str.strip,
    'values': lambda d: list(d.values())
}


class Error(Exception):
    pass


class Return(Exception):
    pass


class Break(Exception):
    pass


class Continue(Exception):
    pass


class Exit(Exception):
    pass


def expr(source):
    return ast.parse(source.strip(), mode="eval").body


def parse(source, filename):
    """Build nested instruction lists. Each instruction carries its original location."""
    root = []
    block = root
    stack = []
    for number, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(('#', '//')):
            continue
        location = f"{filename}:{number}"
        try:
            word, *tail = line.split(None, 1)
            cmd, arg = word.upper(), tail[0] if tail else ''
            if cmd == 'END' and not arg:
                if not stack:
                    raise ValueError('unexpected END')
                if stack[-1][1] == 'TRY':
                    raise ValueError('expected CATCH before END')
                block = stack.pop()[0]
                continue
            if cmd == 'TRY' and not arg:
                block.append((cmd, None, [], [], location))
                stack.append((block, 'TRY'))
                block = block[-1][2]
                continue
            if cmd == 'CATCH' and re.fullmatch(NAME, arg):
                if not stack or stack[-1][1] != 'TRY':
                    raise ValueError('unexpected CATCH')
                parent, _ = stack.pop()
                stack.append((parent, 'CATCH'))
                parent[-1] = ('TRY', arg, *parent[-1][2:])
                block = parent[-1][3]
                continue
            if cmd == 'ELSE' and not arg:
                if not stack or stack[-1][1] != 'IF':
                    raise ValueError('unexpected ELSE')
                parent, _ = stack.pop()
                stack.append((parent, 'ELSE'))
                block = parent[-1][3]
                continue
            body, other = [], []
            inline = None
            if cmd in ('IF', 'WHILE', 'FOR', 'DEF'):
                if cmd == 'DEF':
                    match = re.fullmatch(f'({NAME})' + r'(?:\((.*?)\))?(?:\s+(.+))?', arg)
                    if not match:
                        raise ValueError('expected DEF name(parameters)')
                    name, params, inline = match.groups()
                    params = [p.strip() for p in params.split(',')] if params else []
                    if len(set(params)) != len(params) or any(not re.fullmatch(NAME,p) for p in params):
                        raise ValueError('invalid parameters')
                    data = (name.lower(), params)
                elif cmd == 'FOR':
                    match = re.fullmatch(f'({NAME})' + r'\s+IN\s+(.+)', arg, re.I)
                    if not match:
                        raise ValueError('expected FOR name IN expression')
                    data = (match[1], expr(match[2]))
                else:
                    keyword = 'THEN' if cmd == 'IF' else 'DO'
                    # Ignore delimiter words inside string literals.
                    for sep in re.finditer(r'\s+' + keyword + r'(?:\s+|$)', arg, re.I):
                        try:
                            expr(arg[:sep.start()])
                        except SyntaxError:
                            continue
                        arg, inline = arg[:sep.start()], arg[sep.end():] or None
                        break
                    data = expr(arg)
                block.append((cmd, data, body, other, location))
                if inline:
                    body.extend(parse(inline, location))
                else:
                    stack.append((block, cmd))
                    block = body
                continue
            if cmd in ('SET','ADD','APPEND','INPUT','READ'):
                match = re.fullmatch(f'({NAME})' + r'\s+(?:=\s*)?(.+)', arg)
                if not match:
                    raise ValueError(f'expected {cmd} variable expression')
                data = (match[1], expr(match[2]))
            elif cmd in ('PRINT','RETURN','CALL','LEN'):
                data = expr(arg)
            elif cmd in ('WRITE','PUT','RANDOM'):
                if cmd == 'RANDOM' and ',' not in arg:
                    arg = ','.join(arg.split())
                data = expr('[' + arg + ']').elts
                if len(data) != (3 if cmd == 'PUT' else 2):
                    raise ValueError('wrong number of arguments')
            elif cmd in ('IMPORT','VNED'):
                if cmd == 'VNED':
                    if not arg.upper().startswith('INSTALL '):
                        raise ValueError('expected VNED INSTALL module')
                    arg = arg[8:].strip()
                if not re.fullmatch(NAME, arg):
                    raise ValueError('expected a local module name')
                data = arg
            elif cmd in ('EXIT', 'BREAK', 'CONTINUE') and not arg:
                data = None
            elif not arg and re.fullmatch(NAME, word):
                cmd, data = 'CALL', expr(word+'()')
            else:
                raise ValueError(f'unknown command or invalid arguments: {word}')
            block.append((cmd, data, body, other, location))
        except (ValueError, SyntaxError) as exc:
            raise Error(f"{location}: {exc}") from exc
    if stack:
        raise Error(f"{stack[-1][0][-1][4]}: missing END")
    return root


class Runtime:
    def __init__(self, root=Path.cwd(), modules=None, args=()):
        self.root = root
        self.modules = modules
        self.globals = {'true': True, 'false': False, 'null': None, 'args': list(args)}
        self.functions = {}
        self.loaded = set()

    def value(self, node, scope):
        def val(n):
            return self.value(n, scope)
        if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool, type(None)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in scope:
                return scope[node.id]
            if node.id in self.globals:
                return self.globals[node.id]
            raise ValueError('unknown variable ' + node.id)
        if isinstance(node, (ast.List, ast.Tuple)):
            return [val(n) for n in node.elts]
        if isinstance(node, ast.Dict):
            return {val(k): val(v) for k,v in zip(node.keys, node.values)}
        if isinstance(node, ast.Subscript):
            return val(node.value)[val(node.slice)]
        if isinstance(node, ast.Slice):
            return slice(*(val(n) if n else None for n in (node.lower,node.upper,node.step)))
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            return BINARY[type(node.op)](val(node.left), val(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
            return UNARY[type(node.op)](val(node.operand))
        if isinstance(node, ast.BoolOp):
            return (all if isinstance(node.op, ast.And) else any)(val(n) for n in node.values)
        if isinstance(node, ast.Compare):
            left = val(node.left)
            for operation, item in zip(node.ops, node.comparators):
                right = val(item)
                if type(operation) not in COMPARE or not COMPARE[type(operation)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id.lower()
            values = [val(n) for n in node.args]
            if name in self.functions:
                params, body = self.functions[name]
                if len(params) != len(values):
                    raise ValueError(f"{name} expects {len(params)} arguments")
                try:
                    self.execute(body, dict(zip(params, values)))
                except Return as result:
                    return result.args[0]
                except (Break, Continue):
                    raise ValueError("loop command outside loop")
                return None
            if name in BUILTINS:
                return BUILTINS[name](*values)
            raise ValueError('unknown function ' + name)
        raise ValueError('unsupported expression: ' + type(node).__name__)

    def data_file(self, name):
        if not isinstance(name,str) or not re.fullmatch(r'[\w-]+\.(txt|json|csv)', name):
            raise ValueError("use a local .txt, .json or .csv filename")
        path = self.root / name
        if path.is_symlink() or path.resolve().parent != self.root.resolve():
            raise ValueError("data links are not supported")
        return path

    def load(self, name):
        if name in self.loaded:
            return
        filename = name + '.vned'
        if self.modules is not None:
            source = self.modules[filename]
        else:
            source = (self.root / filename).read_text(encoding='utf-8-sig')
        self.loaded.add(name)
        try:
            self.execute(parse(source, filename), self.globals)
        except Exception:
            self.loaded.discard(name)
            raise

    def execute(self, instructions, scope):
        def val(node):
            return self.value(node, scope)
        for cmd, arg, body, other, location in instructions:
            try:
                if cmd == 'PRINT':
                    print(val(arg))
                elif cmd == 'LEN':
                    print(len(str(val(arg))))
                elif cmd == 'RANDOM':
                    print(random.randint(*map(val, arg)))
                elif cmd == 'SET':
                    scope[arg[0]] = val(arg[1])
                elif cmd == 'ADD':
                    key, delta = arg
                    scope[key] = (scope[key] if key in scope else self.globals[key]) + val(delta)
                elif cmd == 'APPEND':
                    key, item = arg
                    (scope[key] if key in scope else self.globals[key]).append(val(item))
                elif cmd == 'PUT':
                    obj, key, item = map(val, arg)
                    obj[key] = item
                elif cmd == 'INPUT':
                    scope[arg[0]] = input(str(val(arg[1])))
                elif cmd == 'READ':
                    scope[arg[0]] = self.data_file(val(arg[1])).read_text(encoding='utf-8')
                elif cmd == 'WRITE':
                    self.data_file(val(arg[0])).write_text(str(val(arg[1])), encoding='utf-8')
                elif cmd == 'IF':
                    self.execute(body if val(arg) else other, scope)
                elif cmd == 'TRY':
                    try:
                        self.execute(body, scope)
                    except Error as exc:
                        scope[arg] = str(exc)
                        self.execute(other, scope)
                elif cmd in ('WHILE','FOR'):
                    try:
                        if cmd == 'WHILE':
                            while val(arg):
                                try:
                                    self.execute(body, scope)
                                except Continue:
                                    continue
                        else:
                            for item in val(arg[1]):
                                scope[arg[0]] = item
                                try:
                                    self.execute(body, scope)
                                except Continue:
                                    continue
                    except Break:
                        pass
                elif cmd == 'CONTINUE':
                    raise Continue
                elif cmd == 'BREAK':
                    raise Break
                elif cmd == 'DEF':
                    self.functions[arg[0]] = (arg[1], body)
                elif cmd == 'CALL':
                    val(arg)
                elif cmd == 'RETURN':
                    raise Return(val(arg))
                elif cmd in ('IMPORT','VNED'):
                    self.load(arg)
                elif cmd == 'EXIT':
                    raise Exit
            except (Break, Continue, Return, Exit, Error):
                raise
            except Exception as exc:
                raise Error(f"{location}: {exc}") from exc

    def run(self, source, filename='<console>'):
        try:
            self.execute(parse(source, filename), self.globals)
        except (Break, Continue, Return) as exc:
            raise Error(f'{filename}: misplaced {type(exc).__name__.upper()}') from exc


def repl():
    print(f'VNED {VERSION}  |  END closes a block. EXIT quits.')
    runtime = Runtime(Path.cwd())
    lines = []
    while True:
        try:
            lines.append(input('... ' if lines else 'vned> '))
            runtime.run('\n'.join(lines))
        except Error as exc:
            if str(exc).endswith(': missing END'):
                continue
            print(exc, file=sys.stderr)
        except EOFError:
            return
        lines.clear()


def main():
    parser = argparse.ArgumentParser(description='VNED runtime and package tools')
    parser.add_argument('--version', action='version', version=VERSION)
    parser.add_argument('--open', action='store_true', help='interactive Explorer mode')
    parser.add_argument('--pack', nargs=2, metavar=('FOLDER','OUTPUT.vnedpack'))
    parser.add_argument('file', nargs='?', type=Path)
    parser.add_argument('args', nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    try:
        if opts.pack:
            pack(*map(Path, opts.pack))
        elif not opts.file:
            repl()
        else:
            file = opts.file.resolve()
            suffix = file.suffix.lower()
            if suffix == '.vfdn':
                print(json.dumps(inspect_vfdn(file), indent=2))
                return 0
            if suffix not in ('.vned','.vn','.vnedpack'):
                raise Error('Expected .vn, .vned, .vnedpack or .vfdn')
            if opts.open and input(f'Run {file}? Only run trusted code. [y/N] ').lower() != 'y':
                return 0
            modules = load_pack(file) if suffix == '.vnedpack' else None
            source = modules['main.vned'] if modules else file.read_text(encoding='utf-8-sig')
            Runtime(file.parent, modules, opts.args).run(source, file.name)
    except Exit:
        pass
    except (Error, ValueError, OSError, zipfile.BadZipFile, EOFError, RuntimeError) as exc:
        print(f'VNED: {exc}', file=sys.stderr)
        return 1
    finally:
        if opts.open and sys.stdin.isatty():
            try:
                input('Press Enter to close.')
            except EOFError:
                pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
