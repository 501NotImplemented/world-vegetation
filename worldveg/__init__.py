"""Real vegetation for X-Plane 12, for any country."""
import os

# Processes provide the parallelism; without this each one also starts a thread per core. Must come before importing numpy.
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")
