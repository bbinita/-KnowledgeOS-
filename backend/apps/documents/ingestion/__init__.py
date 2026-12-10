"""Text extraction, chunking and the ingestion pipeline.

The pipeline is deliberately framework-light: functions take a `Document` row
and update it. Celery is only the transport that calls `run_ingestion`; tests
can therefore exercise the real logic without a broker.
"""
