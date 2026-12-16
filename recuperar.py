"""Recuperação explícita para arquivo novo, nunca substitui um banco."""

import argparse
import memoria

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup")
    parser.add_argument("destino")
    args = parser.parse_args()
    print("Cópia verificada em", memoria.restaurar(args.backup, args.destino))
