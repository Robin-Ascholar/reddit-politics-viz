"""Small dependency-free-of-pandas interfaces for the downstream analysis owner."""

from src.preprocessing.derived import rows, verify_inventory


def iter_model_chunks(directory, split=None, verify=True):
    """Yield bounded chunks; selected model tokenizers must still enforce token limits."""
    if split not in {None, "train", "validation", "test"}:
        raise ValueError("Unknown split")
    if verify:
        manifest = verify_inventory(directory)
        if manifest.get("kind") != "analysis_ready":
            raise ValueError("Expected an analysis-ready package")
    from pathlib import Path
    for row in rows(Path(directory) / "model_chunks.parquet"):
        if split is None or row["split"] == split:
            yield row


def iter_records_with_predictions(directory, predictions):
    """Broadcast one aggregated prediction per model document back to observations.

    Chunk-score aggregation and the meaning/calibration of model outputs belong to
    the chosen model. This function deliberately accepts document-level rows only.
    """
    from pathlib import Path
    index = {}
    for prediction in predictions:
        model_id = prediction.get("model_document_id")
        if not isinstance(model_id, str) or not model_id or "chunk_id" in prediction:
            raise ValueError("Provide one aggregated prediction per model_document_id")
        if model_id in index:
            raise ValueError("Duplicate model-document prediction")
        index[model_id] = {key: value for key, value in prediction.items() if key != "model_document_id"}
    known = {row["model_document_id"] for row in rows(Path(directory) / "document_index.parquet", ["model_document_id", "is_recommended"]) if row["is_recommended"]}
    if set(index) - known:
        raise ValueError("Predictions contain unknown or excluded model-document IDs")
    for row in rows(Path(directory) / "record_index.parquet"):
        prediction = index.get(row["model_document_id"]) if row["is_recommended"] else None
        yield {**row, "prediction": prediction,
               "prediction_status": "excluded" if not row["is_recommended"] else "available" if prediction is not None else "not_available"}
