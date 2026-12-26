"""Loads br_engine_fixed.py (the uploaded engine, unchanged) under the name main.py imports.

The uploaded file imports CGUTeam_pb2 / CGUFF_pb2; this repo ships the same protobuf
modules as PANZXTeam_pb2 / PANZXFF_pb2, so they are aliased here instead of editing it.
"""
import sys
import PANZXTeam_pb2
import PANZXFF_pb2

sys.modules.setdefault('CGUTeam_pb2', PANZXTeam_pb2)
sys.modules.setdefault('CGUFF_pb2', PANZXFF_pb2)

import br_engine_fixed

# main.py's clan join uses these two helpers; the uploaded engine does not define them.
if not hasattr(br_engine_fixed, '_HTTP_REL_OVERRIDE'):
    br_engine_fixed._HTTP_REL_OVERRIDE = {}
if not hasattr(br_engine_fixed, '_http_rel_candidates'):
    def _http_rel_candidates(release_version, host='default'):
        rv = str(release_version or 'OB56').strip() or 'OB56'
        if rv == 'OB55':
            rv = 'OB56'
        return [rv]
    br_engine_fixed._http_rel_candidates = _http_rel_candidates

sys.modules[__name__] = br_engine_fixed
