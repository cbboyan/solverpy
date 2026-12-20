import pytest

from solverpy.solver.plugins.shell.limits import Limits


def make(limit: str) -> Limits:
   return Limits(limit, {})


# --- parsing ---

def test_timeout_only():
   lim = make("T5")
   assert lim.timeout == 5
   assert lim.memory is None
   assert lim.limit == "T5"


def test_timeout_large():
   lim = make("T300")
   assert lim.timeout == 300


def test_timeout_and_memory():
   lim = make("T10-M512")
   assert lim.timeout == 10
   assert lim.memory == 512.0


def test_str():
   assert str(make("T5")) == "T5"
   assert str(make("T10-M512")) == "T10-M512"


def test_missing_T_raises():
   with pytest.raises((AssertionError, Exception)):
      make("M512")


# --- comparison ---

def test_lt_timeout():
   assert make("T5") < make("T10")
   assert not (make("T10") < make("T5"))


def test_lt_equal():
   assert not (make("T5") < make("T5"))


def test_gt_timeout():
   assert make("T10") > make("T5")


# --- builder ---

def test_builder_string_format():
   lim = Limits("T5", {"T": "--time-limit=%s"})
   assert lim.strategy == "--time-limit=5"


def test_builder_callable():
   lim = Limits("T5", {"T": lambda x: f"--cpu={x}"})
   assert lim.strategy == "--cpu=5"


def test_builder_empty():
   lim = Limits("T5", {})
   assert lim.strategy == ""


# --- strategy property ---

def test_strategy_cmdline():
   lim = Limits("T5", {"T": "--time=%s"}, cmdline=True)
   assert lim.strategy == "--time=5"


def test_strategy_no_cmdline():
   lim = Limits("T5", {"T": "--time=%s"}, cmdline=False)
   assert lim.strategy == "--time=5"


# --- instruction limits (I, 10^9 instructions) ---

def test_instructions_only():
   lim = make("I32")
   assert lim.instructions == 32
   assert lim.timeout is None
   assert lim.memory is None
   assert str(lim) == "I32"


def test_instructions_with_time_and_memory():
   lim = make("T10-I32-M4")
   assert (lim.timeout, lim.instructions, lim.memory) == (10, 32, 4.0)


def test_lt_instructions():
   assert make("I16") < make("I32")
   assert not (make("I32") < make("I16"))
   assert make("I32") > make("I16")


def test_time_vs_instructions_incomparable():
   assert make("T10").__lt__(make("I32")) is None
   assert make("I32").__lt__(make("T10")) is None


def test_instructions_unsupported_by_builder_raises():
   with pytest.raises(Exception):
      Limits("I32", {"T": "--cpu-limit=%s"})


def test_vampire_instruction_builder():
   from solverpy.solver.atp.vampire import V_BUILDER
   lim = Limits("I32", V_BUILDER)
   assert lim.strategy == "-i 32000"


def test_vampire_instruction_limit_solver():
   from solverpy.solver.atp.vampire import Vampire
   from solverpy.solver.plugins.shell.timeout import Timeout
   v = Vampire("I32")
   assert v._limits.timeout is None
   assert not any(isinstance(p, Timeout) for p in v.decorators)
   assert v._limits.decorate("vampire", "p.p", "") == "vampire -i 32000"
   # no time limit: a long solved run is not turned into a simulated timeout
   result = {"status": "Theorem", "runtime": 99.0, "limit": "I32"}
   assert v.simulate(result)["status"] == "Theorem"
