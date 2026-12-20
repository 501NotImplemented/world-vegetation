"""Рослинність України для X-Plane 12."""
import os

# Паралельність дають процеси; без цього кожен ще створює по потоку на ядро. Має стояти до імпорту numpy.
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")
