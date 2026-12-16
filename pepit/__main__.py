import sys

from .cli import choisir_langue, main

choisir_langue()            # ici et pas dans main() : les tests appellent main() directement
sys.exit(main())
