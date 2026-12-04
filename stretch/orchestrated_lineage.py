"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra.

Một DAG run có job tên dag_id, jobType DAG. Mỗi task có job tên "{dag_id}.{task_id}", jobType TASK,
và facet parent trỏ về DAG run (root cũng là DAG run). Nhờ đó Marquez/DataHub nối task với DAG.
Hằng số và hàm kiểm nằm ở stretch/ol_facets.py; runId dùng lib.clock.run_id(batch, job).
"""
from collections import defaultdict
from datetime import timedelta

from lib.clock import parse_utc, run_id, utc
from lib.runevent import RUN_SCHEMA
from stretch.ol_facets import JOB_TYPE_SCHEMA, NAMESPACE, PARENT_SCHEMA, PRODUCER


def _job_type_facet(job_type: str) -> dict:
    return {
        "_producer": PRODUCER,
        "_schemaURL": JOB_TYPE_SCHEMA,
        "processingType": "BATCH",
        "integration": "AIRFLOW",
        "jobType": job_type,
    }


def _parent_facet(dag_id: str, dag_run_id: str) -> dict:
    return {
        "_producer": PRODUCER,
        "_schemaURL": PARENT_SCHEMA,
        "run": {"runId": dag_run_id},
        "job": {"namespace": NAMESPACE, "name": dag_id},
        "root": {
            "run": {"runId": dag_run_id},
            "job": {"namespace": NAMESPACE, "name": dag_id},
        },
    }


def _dataset(name: str) -> dict:
    return {"namespace": NAMESPACE, "name": name, "facets": {}}


def _make_event(event_type: str, event_time: str, job_name: str, run_uuid: str,
                job_facets: dict, run_facets: dict, inputs: list, outputs: list) -> dict:
    return {
        "eventType": event_type,
        "eventTime": event_time,
        "producer": PRODUCER,
        "schemaURL": RUN_SCHEMA + "#/$defs/RunEvent",
        "run": {"runId": run_uuid, "facets": run_facets},
        "job": {"namespace": NAMESPACE, "name": job_name, "facets": job_facets},
        "inputs": inputs,
        "outputs": outputs,
    }


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Nhận dag_id, logical_date UTC dạng "...Z", danh sách task theo thứ tự chạy
    [{"task_id", "inputs": [tên dataset], "outputs": [tên dataset]}] và task lỗi (nếu có).
    Trả danh sách RunEvent 2-0-2 theo thứ tự thời gian:
    DAG START, rồi mỗi task START và COMPLETE (task lỗi phát FAIL, các task sau không chạy),
    cuối cùng DAG COMPLETE hoặc FAIL.

    Quy ước:
    - batch = "{dag_id}/{logical_date}"; runId = run_id(batch, tên job).
    - eventTime = logical_date + i giây, i là chỉ số sự kiện trong danh sách (0, 1, 2, ...).
    - job.facets.jobType: processingType "BATCH", integration "AIRFLOW", jobType "DAG" hoặc "TASK".
    - Sự kiện task có run.facets.parent: run.runId và job của DAG, root cũng trỏ về DAG run.
    - Dataset dùng namespace NAMESPACE, facets rỗng. Sự kiện DAG không có inputs/outputs.
    Mọi facet có _producer = PRODUCER và _schemaURL đúng phiên bản. validate_full phải qua.

    Khi bị kẹt, xem docs/STRETCH.md mục S11 và tài liệu Airflow OpenLineage "Job hierarchy".
    """
    batch = f"{dag_id}/{logical_date}"
    dag_run_id = run_id(batch, dag_id)
    base_time = parse_utc(logical_date)
    events: list[dict] = []

    def next_time() -> str:
        return utc(base_time + timedelta(seconds=len(events)))

    dag_job_facets = {"jobType": _job_type_facet("DAG")}
    events.append(_make_event("START", next_time(), dag_id, dag_run_id, dag_job_facets, {}, [], []))

    dag_failed = False
    parent = _parent_facet(dag_id, dag_run_id)
    task_job_facets = {"jobType": _job_type_facet("TASK")}
    for task in tasks:
        task_id = task["task_id"]
        job_name = f"{dag_id}.{task_id}"
        task_run_id = run_id(batch, job_name)
        inputs = [_dataset(name) for name in task.get("inputs", [])]
        outputs = [_dataset(name) for name in task.get("outputs", [])]
        run_facets = {"parent": parent}

        events.append(_make_event("START", next_time(), job_name, task_run_id,
                                  task_job_facets, run_facets, inputs, []))
        if failed_task == task_id:
            events.append(_make_event("FAIL", next_time(), job_name, task_run_id,
                                      task_job_facets, run_facets, inputs, []))
            dag_failed = True
            break
        events.append(_make_event("COMPLETE", next_time(), job_name, task_run_id,
                                  task_job_facets, run_facets, inputs, outputs))

    events.append(_make_event("FAIL" if dag_failed else "COMPLETE", next_time(), dag_id, dag_run_id,
                              dag_job_facets, {}, [], []))
    return events


def derive_task_graph(events: list) -> list:
    """Nhận danh sách sự kiện do dag_run_events tạo.
    Chỉ xét sự kiện COMPLETE của task (có facet parent). Một cạnh nối task A → task B khi một output
    của A là input của B và cả hai cùng DAG run. Trả [{"upstream", "downstream", "dataset"}]
    với upstream/downstream là tên job, sắp theo (upstream, downstream, dataset).
    """
    by_dag: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        if event.get("eventType") != "COMPLETE":
            continue
        parent = event.get("run", {}).get("facets", {}).get("parent")
        if parent is None:
            continue
        by_dag[parent["run"]["runId"]].append(event)

    edges: set[tuple[str, str, str]] = set()
    for task_events in by_dag.values():
        outputs_by_ds: dict[str, list[str]] = defaultdict(list)
        inputs_by_ds: dict[str, list[str]] = defaultdict(list)
        for event in task_events:
            job_name = event["job"]["name"]
            for ds in event.get("outputs", []):
                outputs_by_ds[ds["name"]].append(job_name)
            for ds in event.get("inputs", []):
                inputs_by_ds[ds["name"]].append(job_name)
        for dataset_name, producers in outputs_by_ds.items():
            for upstream in producers:
                for downstream in inputs_by_ds.get(dataset_name, []):
                    if upstream != downstream:
                        edges.add((upstream, downstream, dataset_name))

    return [
        {"upstream": upstream, "downstream": downstream, "dataset": dataset}
        for upstream, downstream, dataset in sorted(edges)
    ]
