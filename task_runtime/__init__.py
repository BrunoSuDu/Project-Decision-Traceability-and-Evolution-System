"""Member C: task execution, worker, polling and runtime configuration.

The Web/API process and the worker share this codebase but use separate entry points
(`python -m task_runtime web` and `python -m task_runtime worker`). Both use the same
independent database: B's review schema plus C's runtime tables (tasks, attempts,
frozen unit manifests, mutation receipts and source observations).
"""
