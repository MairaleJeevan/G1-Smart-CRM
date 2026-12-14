"""Deterministic graders. Pure functions over production output types: no I/O, no model.

Free-text accuracy (part of M7) needs a grading model and a human reviewer (LLD 6.16.3), so
it is never graded here: such cases are reported as not graded.
"""
