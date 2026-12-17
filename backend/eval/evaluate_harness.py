"""CLI compatibility shim forwarding to app.eval.evaluate_harness."""

from app.eval.evaluate_harness import main, run_benchmark

__all__ = ["run_benchmark", "main"]

if __name__ == "__main__":
    main()
