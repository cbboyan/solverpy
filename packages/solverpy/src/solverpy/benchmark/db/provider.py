from typing import Any, Callable, TYPE_CHECKING
from ...solver.object import SolverPyObj

if TYPE_CHECKING:
   from ...task.solvertask import SolverTask
   from ...tools.typing import ProviderMaker


class _ProviderMaker(SolverPyObj):
   """Picklable callable factory for a Provider subclass with preset kwargs."""

   def __init__(self, cls: type, **kwargs):
      SolverPyObj.__init__(self, cls_name=cls.__name__, **kwargs)
      self._cls = cls
      self._mkwargs = kwargs

   def __call__(
      self,
      bid: str,
      sid: str,
      limit: (str | None) = None,
   ):
      return self._cls(bid, sid, limit, **self._mkwargs)


class Provider(SolverPyObj):
   """A data provider that stores and/or queries results of tasks."""

   def __init__(
      self,
      bid: str,
      sid: str,
      limit: (str | None) = None,
      caching: bool = False,
   ):
      self.bid = bid
      self.sid = sid
      self.limit = limit
      self.caching = caching
      self._uptodate = False
      "call store for cached results."

   @classmethod
   def Maker(cls, **kwargs) -> "ProviderMaker":
      return _ProviderMaker(cls, **kwargs)

   def query(
      self,
      task: "SolverTask",
   ) -> (dict[str, Any] | None):
      """Return the cached result for `task` or None if not available."""
      del task  # unused argument
      return None

   def store(
      self,
      task: "SolverTask",
      result: dict[str, Any],
   ):
      """New result for `task` was found.  Update the cache."""
      del task, result  # unused arguments
      pass

   def cached(
      self,
      task: "SolverTask",
      result: dict[str, Any],
   ):
      """Announcement that the cached `result` for `task` was found."""
      if self.caching:
         self.store(task, result)

   def commit(self) -> None:
      """Save/flush the data."""
      pass

   def close(self) -> None:
      """Release resources without committing pending work."""

   def check(self, task: "SolverTask") -> None:
      if (self.bid != task.bid) or (self.sid != task.sid):
         raise Exception("Error: Operation on invalid bid/sid in a provider.")

