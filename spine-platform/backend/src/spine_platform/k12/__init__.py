"""K-12 spine generation (Phase E): ported from the reference app/services/k12 and agents graph.

Pure steps (params, rows, assessment, build, fill) make no database or model calls. The model is
reached only through an injected ``ChatProvider``. ``service`` owns the request, worker and read
entries and the DRAFT write path.
"""
