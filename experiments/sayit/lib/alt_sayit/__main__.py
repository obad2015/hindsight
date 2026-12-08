import sys

from alt_sayit import marker
from nsit import doctor, enforce, expiry, hookmain, scope, stale

hookmain.MODULES = (expiry, marker, scope, enforce, stale, doctor)
sys.exit(hookmain.main(sys.argv))
