"""Reproduce the H6 study using the common H CLI and the H6 contract definitions."""

from experiments.full_application_rl.v13.local_generation_v3.h6_study import V6
from tools.lg3_h_v5 import main

if __name__ == "__main__":
    main(V6)
