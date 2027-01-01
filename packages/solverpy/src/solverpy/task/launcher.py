from typing import Any, TYPE_CHECKING, Sequence
import logging
import os
import multiprocessing as mp

from .task import runtask, runtask_single
from ..report.talker.talker import Talker

if TYPE_CHECKING:
   from .task import Task

logger = logging.getLogger(__name__)

WAIT = 365 * 24 * 60 * 60  # a year


def run(
   tasks: list["Task"],
   cores: int = 4,
   chunksize: int = 1,
) -> list[Any]:
   """Launch `tasks` in parallel on multiple cores and return results.

   :param tasks:  list of task to be executed (instances of Task)
   :param cores:  number of worker threads (Default value = 4)
   :param chunksize:  chunksize for Pool.map_async (Default value = 1)
   """
   pool = mp.get_context("forkserver").Pool(cores)
   try:
      runner = pool.map_async(runtask_single, tasks, chunksize=chunksize)
      results = runner.get(WAIT)
      pool.close()
      pool.join()
      return results
   except (Exception, KeyboardInterrupt):
      pool.terminate()
      raise 


def _roots(roots: dict[str, str | None]) -> None:
   """A long-lived forkserver may predate a change of database or benchmark."""
   for key, value in roots.items():
      if value is None:
         os.environ.pop(key, None)
      else:
         os.environ[key] = value


def launch(
   tasks: Sequence["Task"],
   talker: Talker = Talker(),
   cores: int = 4,
   chunksize: int = 1,
   pool_context: str = "forkserver",
   **others: Any,
) -> list[Any]:
   del others  # unused argument
   ret = {}
   logger.debug(f"launching pool with {cores} workers for {len(tasks)} tasks")
   roots = {k: os.getenv(k) for k in ("SOLVERPY_DB", "SOLVERPY_BENCHMARKS")}
   with mp.get_context(pool_context).Pool(cores, initializer=_roots, initargs=(roots,)) as pool:
      tids = {}
      for (n,task) in enumerate(tasks):
         task.tid = n
         tids[n] = task
      talker.eval_launch(tasks)
      try:
         # TODO: eliminate runtask and make it runtask2
         results = pool.imap_unordered(
            runtask,
            tasks,
            chunksize=chunksize,
         )
         count = 0
         logger.debug("pool started")
         for (tid, result) in results:
            talker.eval_taskdone(tids[tid], result)
            ret[tid] = result
            count += 1
         logger.debug(f"all tasks done: {len(tasks)} total")
         pool.close()
      except KeyboardInterrupt:
         logger.debug("pool terminated (keyboard interupt)")
         pool.terminate()
         talker.terminate()
         #sys.exit(0)
         raise
      finally:
         logger.debug(f"pool join")
         pool.join()
         logger.debug(f"pool closed")
         talker.eval_done()
   return [ret[task.tid] for task in tasks]  # TODO: make it return ret directly
