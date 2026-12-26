r"""ggml called directly from Python, without llama.dll: make a few tensors, let one device compute with them, read the result.

ggml is the part of llama.cpp that calculates. This module is for checks of single steps, such as one matrix product, with any engine
folder of build b13683. It prints nothing and takes no lock: the program that uses it holds the engine lock, and sets the switches of
the patches in os.environ before it makes a Ggml.

    from ggml_direct import Ggml

    ggml = Ggml(folder)                        # only one folder per program, because all of them hold DLLs with the same names
    with ggml.graph("Vulkan0") as g:           # or "CPU"
        x = g.put(array)                       # float32 or int32. The last axis of numpy is the first one of ggml
        w = g.put(data, 12, (4096, 1024))      # any other type: its bytes, the number of the type (12 is Q4_K), its size in ggml's order
        y = g.call("ggml_mul_mat", w, x)       # any function of ggml.h that takes the context first and returns a tensor
        result, = g.run(y)                     # the content of each wanted tensor as a numpy array
    ggml.said("shared inputs in use")          # has the engine logged this text?

To time a step: g.prepare(y) once, then g.compute() as often as needed (it returns when the device has finished), then g.read(y).
A tensor is a pointer to the real structure. So a node can be changed by hand before run or prepare: y.contents.op_params[3] = 1
Any other function of the two DLLs: ggml.function("ggml_quantize_chunk", result type, argument types)
"""
import contextlib
import ctypes as C
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np

I, L, Z, B, P = C.c_int32, C.c_int64, C.c_size_t, C.c_bool, C.c_void_p
LOG = C.CFUNCTYPE(None, C.c_int, C.c_char_p, P)
F32, I32 = 0, 26  # enum ggml_type
KINDS = {np.dtype(np.float32): F32, np.dtype(np.int32): I32}
OUTPUT = 2  # GGML_TENSOR_FLAG_OUTPUT


class GgmlError(Exception):
    pass


class Tensor(C.Structure):
    """struct ggml_tensor, in the order of ggml.h. Ggml() checks it against the DLL."""


T = C.POINTER(Tensor)
Tensor._fields_ = [("type", C.c_int), ("buffer", P), ("ne", L * 4), ("nb", Z * 4), ("op", C.c_int), ("op_params", I * 16), ("flags", I),
                   ("src", T * 10), ("view_src", T), ("view_offs", Z), ("data", P), ("name", C.c_char * 64), ("extra", P),
                   ("padding", C.c_char * 8)]


class InitParams(C.Structure):
    _fields_ = [("mem_size", Z), ("mem_buffer", P), ("no_alloc", B)]


FUNCTIONS = [  # name, result, arguments
    ("ggml_log_set", None, LOG, P),
    ("ggml_init", P, InitParams),
    ("ggml_free", None, P),
    ("ggml_tensor_overhead", Z),
    ("ggml_graph_overhead", Z),
    ("ggml_new_tensor_4d", T, P, C.c_int, L, L, L, L),
    ("ggml_set_name", T, T, C.c_char_p),
    ("ggml_nbytes", Z, T),
    ("ggml_is_contiguous", B, T),
    ("ggml_op_desc", C.c_char_p, T),
    ("ggml_new_graph", P, P),
    ("ggml_build_forward_expand", None, P, T),
    ("ggml_graph_n_nodes", C.c_int, P),
    ("ggml_graph_node", T, P, C.c_int),
    ("ggml_backend_load_all_from_path", None, C.c_char_p),
    ("ggml_backend_dev_by_name", P, C.c_char_p),
    ("ggml_backend_dev_init", P, P, C.c_char_p),
    ("ggml_backend_supports_op", B, P, T),
    ("ggml_backend_alloc_ctx_tensors", P, P, P),
    ("ggml_backend_buffer_free", None, P),
    ("ggml_backend_tensor_set", None, T, P, Z, Z),
    ("ggml_backend_tensor_get", None, T, P, Z, Z),
    ("ggml_backend_graph_compute", C.c_int, P, P),
]


class Ggml:
    """The DLLs of one engine folder."""

    def __init__(self, folder):
        os.add_dll_directory(str(folder))
        self.dlls = [C.CDLL(str(Path(folder) / name)) for name in ("ggml-base.dll", "ggml.dll")]
        self.lib = SimpleNamespace(**{name: self.function(name, *kinds) for name, *kinds in FUNCTIONS})
        self.log, self.devices = [], {}
        self.logger = LOG(lambda level, text, data: self.log.append(text or b""))  # has to live as long as the DLLs
        self.lib.ggml_log_set(self.logger, None)
        with Graph(self, None) as g:  # the name stands almost at the end of the structure, so it shows whether everything before it fits
            seen = self.lib.ggml_set_name(g.put(np.zeros((3, 5), np.float32)), b"layout").contents
            if (seen.name, list(seen.ne), list(seen.nb)) != (b"layout", [5, 3, 1, 1], [4, 20, 60, 60]):
                raise GgmlError("struct ggml_tensor looks different in these DLLs")
        self.lib.ggml_backend_load_all_from_path(str(folder).encode())

    def function(self, name, result=T, *arguments):
        """A function of one of the two DLLs. Without arguments, ctypes does not check what it is called with."""
        for dll in self.dlls:
            with contextlib.suppress(AttributeError):
                found = dll[name]
                found.restype, found.argtypes = result, arguments or None
                return found
        raise GgmlError(f"neither ggml-base.dll nor ggml.dll has the function {name}")

    def device(self, name):
        if name not in self.devices:
            found = self.lib.ggml_backend_dev_by_name(name.encode())
            backend = found and self.lib.ggml_backend_dev_init(found, None)
            if not backend:
                raise GgmlError(f"there is no device {name}, or it did not start:\n{self.text()[-2000:]}")
            self.devices[name] = backend
        return self.devices[name]

    def graph(self, device):
        return Graph(self, self.device(device))

    def text(self):
        return b"".join(self.log).decode("utf-8", "replace")

    def said(self, text):
        return text in self.text()


class Graph:
    """One calculation. The end of the with block gives all its memory back."""

    def __init__(self, ggml, device):
        self.ggml, self.lib, self.device = ggml, ggml.lib, device
        self.context = self.lib.ggml_init(InitParams(256 * self.lib.ggml_tensor_overhead() + self.lib.ggml_graph_overhead(), None, True))
        self.inputs, self.nodes, self.buffer = [], None, None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.buffer:
            self.lib.ggml_backend_buffer_free(self.buffer)
        self.lib.ggml_free(self.context)

    def put(self, data, kind=None, ne=None):
        """An input with this content."""
        data = np.ascontiguousarray(data)
        if kind is None:
            kind, ne = KINDS[data.dtype], data.shape[::-1]
        tensor = self.lib.ggml_new_tensor_4d(self.context, kind, *ne, *[1] * (4 - len(ne)))
        if self.lib.ggml_nbytes(tensor) != data.nbytes:
            raise GgmlError(f"{data.nbytes} bytes for a tensor of {self.lib.ggml_nbytes(tensor)} bytes")
        self.inputs.append((tensor, data))
        return tensor

    def call(self, name, *arguments):
        """A new node. Whole numbers go in with 64 bits, which on this processor also fits an int or a bool, others as float."""
        return self.ggml.function(name)(P(self.context), *(C.c_float(a) if isinstance(a, float) else L(a) if isinstance(a, int) else a
                                                           for a in arguments))

    def prepare(self, *wanted):
        """Gives every tensor its own place in the device's memory and fills the inputs. The nodes are computed in the order in which
        the wanted tensors need them."""
        self.nodes = self.lib.ggml_new_graph(self.context)
        for tensor in wanted:
            tensor.contents.flags |= OUTPUT  # otherwise the device may merge it with the next node and never write it
            self.lib.ggml_build_forward_expand(self.nodes, tensor)
        for i in range(self.lib.ggml_graph_n_nodes(self.nodes)):
            node = self.lib.ggml_graph_node(self.nodes, i)
            if not self.lib.ggml_backend_supports_op(self.device, node):
                raise GgmlError(f"the device cannot compute node {i}, {self.lib.ggml_op_desc(node).decode()}, in this form")
        self.buffer = self.lib.ggml_backend_alloc_ctx_tensors(self.context, self.device)
        if not self.buffer:
            raise GgmlError("no memory for the tensors, or prepare was called twice")
        for tensor, data in self.inputs:
            self.lib.ggml_backend_tensor_set(tensor, data.ctypes.data, 0, data.nbytes)

    def compute(self):
        if code := self.lib.ggml_backend_graph_compute(self.device, self.nodes):
            raise GgmlError(f"computing ended with status {code}:\n{self.ggml.text()[-2000:]}")

    def read(self, tensor):
        """The content of a float32 or int32 tensor. Leading axes with the length 1 are left out."""
        kind = {number: dtype for dtype, number in KINDS.items()}[tensor.contents.type]
        shape = list(tensor.contents.ne)[::-1]
        while len(shape) > 1 and shape[0] == 1:
            shape.pop(0)
        data = np.empty(shape, kind)
        if not self.lib.ggml_is_contiguous(tensor) or data.nbytes != self.lib.ggml_nbytes(tensor):
            raise GgmlError("only a tensor without gaps can be read")
        self.lib.ggml_backend_tensor_get(tensor, data.ctypes.data, 0, data.nbytes)
        return data

    def run(self, *wanted):
        self.prepare(*wanted)
        self.compute()
        return [self.read(tensor) for tensor in wanted]
