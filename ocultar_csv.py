import csv
import sys

from componente import ocultar

with open(sys.argv[1], encoding="utf-8", newline="") as origen, open(sys.argv[2], "w", encoding="utf-8", newline="") as destino:
    escritor = csv.writer(destino)
    escritor.writerow(["derivacion_id", "texto"])
    for fila in csv.DictReader(origen):
        escritor.writerow([fila["derivacion_id"], ocultar(fila["texto"])])
