import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

from api_server import API, loopback
from jsonl_records import encode_record
from pipeline_event import event, normalize, effect_bytes, Rejected
from pipeline_extract import pages, export_profiles, require_page, fetch_page
from pipeline_store import connect, ingest, report, relay_one, commit_record, register
from pipeline_quality import ShapeCohort, Projection
from pipeline_time import Windows, Circuit, Retryable, RetryBudget, OpenCircuit, retry
from jsonl_checkpoint import export_identity
from jsonl_records import records


def packed(*values):
    return b"".join(encode_record(v) for v in values)


class EventAdmission(unittest.TestCase):
    def test_versions_normalize_equal(self):
        self.assertEqual(effect_bytes(normalize(event("e", v=1))),
                         effect_bytes(normalize(event("e", v=2))))

    def test_unknown_version(self):
        with self.assertRaisesRegex(Rejected, "unknown-version"):
            normalize(event("e") | {"v": 3})

    def test_boolean_and_float_version(self):
        for v in (True, 1.0):
            with self.subTest(v=v), self.assertRaisesRegex(Rejected, "envelope"):
                normalize(event("e") | {"v": v})

    def test_unknown_keys_and_missing(self):
        for value in (event("e") | {"extra": 1},
                      {k: v for k, v in event("e").items() if k != "views"}):
            with self.subTest(value=value), self.assertRaisesRegex(Rejected, "shape"):
                normalize(value)

    def test_number_profile(self):
        for delta in (1.0, True, 0, -1, 1001, "1"):
            with self.subTest(delta=delta), self.assertRaises(Rejected):
                normalize(event("e", views=delta))

    def test_time_profile(self):
        for seconds in (0.0, True, -1, 4102444801):
            with self.subTest(seconds=seconds), self.assertRaises(Rejected):
                normalize(event("e", seconds=seconds))

    def test_identifier_and_source(self):
        for value in (event("e\n"), event("x"*49), event(""), event("😃"),
                      event("e") | {"source": "other"}):
            with self.subTest(value=value), self.assertRaises(Rejected):
                normalize(value)

    def test_nested_schema(self):
        for metric in ({"name": "like", "delta": 1},
                       {"name": "profile_view", "delta": 1, "debug": 9},
                       {"name": "profile_view", "delta": 1.0}):
            with self.subTest(metric=metric), self.assertRaises(Rejected):
                normalize(event("e", v=2) | {"metric": metric})


class Store(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def run_bytes(self, raw, name="file", **kwargs):
        return ingest(self.db, name, io.BytesIO(raw), **kwargs)

    def count(self, table):
        return self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def total(self):
        return self.db.execute("SELECT coalesce(sum(views),0) FROM windows").fetchone()[0]

    def test_fixed_mixed_corpus(self):
        raw = packed(event("a", 5, 2), event("b", 65, 3))
        raw += b'{"bad":\n' + packed(event("a", 5, 2, v=2))
        raw += packed(event("a", 5, 9), event("c", 59, 4, v=2),
                      event("d") | {"v": 9})
        self.assertEqual(self.run_bytes(raw), 7)
        self.assertEqual(report(self.db, "file"),
                         dict(bytes=len(raw), committed_bytes=len(raw),
                              handled=7, complete=True, applied=3,
                              duplicate=1, quarantined=3))
        self.assertEqual(self.db.execute(
            "SELECT start,views FROM windows ORDER BY start").fetchall(),
            [(0, 6), (60, 3)])
        self.assertEqual((self.count("inbox"),self.count("outbox")), (3,3))
        self.assertEqual(self.db.execute(
            "SELECT reason FROM outcomes WHERE status='quarantined' ORDER BY ordinal"
        ).fetchall(), [("invalid-json-or-profile",),("event-id-conflict",),("unknown-version",)])
        self.assertEqual(self.run_bytes(raw), 0)

    def test_partial_budget_and_resume(self):
        raw = packed(event("a"),event("b"))
        self.assertEqual(self.run_bytes(raw,limit=1), 1)
        self.assertFalse(report(self.db,"file")["complete"])
        self.assertEqual(self.run_bytes(raw), 1)
        self.assertEqual(self.total(),2)
        self.assertTrue(report(self.db,"file")["complete"])

    def test_exact_budget_requires_completion_observation(self):
        raw = packed(event("a"))
        self.run_bytes(raw,limit=1)
        self.assertFalse(report(self.db,"file")["complete"])
        self.assertEqual(self.run_bytes(raw),0)
        self.assertTrue(report(self.db,"file")["complete"])

    def test_empty_source(self):
        self.assertEqual(self.run_bytes(b""),0)
        self.assertTrue(report(self.db,"file")["complete"])

    def test_source_identity_bound(self):
        self.run_bytes(packed(event("a")),limit=1)
        with self.assertRaisesRegex(ValueError,"identity changed"):
            self.run_bytes(packed(event("b")))
        self.assertEqual(self.total(),1)

    def test_across_exports_duplicate_and_conflict(self):
        self.run_bytes(packed(event("a",views=4)),name="a")
        self.run_bytes(packed(event("a",views=4,v=2),event("a",views=8)),name="b")
        self.assertEqual(self.total(),4)
        self.assertEqual(report(self.db,"b")["duplicate"],1)
        self.assertEqual(report(self.db,"b")["quarantined"],1)

    def test_bounded_oversize_and_recovery(self):
        raw = b"x"*17000+b"\n"+packed(event("a"))
        self.run_bytes(raw)
        self.assertEqual(self.total(),1)
        self.assertEqual(report(self.db,"file")["quarantined"],1)

    def test_duplicate_names(self):
        raw = b'{"v":1,"v":2}\n'+packed(event("a"))
        self.run_bytes(raw)
        self.assertEqual(report(self.db,"file")["quarantined"],1)
        self.assertEqual(self.total(),1)

    def test_unterminated_tail_stalls(self):
        first = packed(event("a"))
        raw = first+packed(event("b")).rstrip(b"\n")
        with self.assertRaisesRegex(ValueError,"complete frame"):
            self.run_bytes(raw)
        self.assertEqual(report(self.db,"file")["committed_bytes"],len(first))
        self.assertFalse(report(self.db,"file")["complete"])
        self.assertEqual(self.total(),1)

    def test_incomplete_oversize_stalls(self):
        with self.assertRaisesRegex(ValueError,"complete frame"):
            self.run_bytes(b"x"*17000)
        self.assertEqual(report(self.db,"file")["handled"],0)

    def test_fault_after_effect_rolls_back_all(self):
        raw=packed(event("a"))
        def fail(stage):
            if stage=="after-effect":
                raise RuntimeError("crash model")
        with self.assertRaises(RuntimeError):
            self.run_bytes(raw,fault=fail)
        self.assertEqual((self.count("inbox"),self.count("outbox"),self.count("outcomes"),self.total()), (0,0,0,0))
        self.assertEqual(report(self.db,"file")["handled"],0)
        self.assertEqual(self.run_bytes(raw),1)

    def test_fault_before_commit_rolls_back_quarantine(self):
        raw=b"{bad}\n"
        def fail(stage):
            if stage=="before-commit":
                raise RuntimeError()
        with self.assertRaises(RuntimeError):
            self.run_bytes(raw,fault=fail)
        self.assertEqual(self.count("outcomes"),0)
        self.run_bytes(raw)
        self.assertEqual(report(self.db,"file")["quarantined"],1)

    def test_lost_result_after_commit(self):
        raw=packed(event("a"))
        def fail(stage):
            if stage=="after-commit":
                raise RuntimeError()
        with self.assertRaises(RuntimeError):
            self.run_bytes(raw,fault=fail)
        self.assertEqual(report(self.db,"file")["handled"],1)
        self.assertEqual(self.run_bytes(raw),0)
        self.assertEqual(self.total(),1)

    def test_stale_source_position_rolls_back(self):
        raw=packed(event("a"),event("b"))
        stream=io.BytesIO(raw)
        digest,size=export_identity(stream)
        register(self.db,"file",digest,size)
        first,second=list(records(stream,require_lf=True))
        with self.assertRaisesRegex(ValueError,"position moved"):
            commit_record(self.db,"file",second)
        self.assertEqual(self.count("inbox"),0)
        commit_record(self.db,"file",first)
        commit_record(self.db,"file",second)
        self.assertEqual(self.total(),2)

    def test_missing_quarantine_destination_stops(self):
        self.db.execute("DROP TABLE outcomes")
        with self.assertRaises(sqlite3.OperationalError):
            self.run_bytes(b"bad\n")
        progress=self.db.execute("SELECT next_byte,handled FROM sources").fetchone()
        self.assertEqual(progress,(0,0))

    def test_relay_lost_confirmation(self):
        self.run_bytes(packed(event("a",views=4)))
        received=[]
        sink={}
        def send(key,body):
            received.append(key)
            if key in sink:
                self.assertEqual(sink[key],body)
            sink[key]=body
        def fault(_):
            raise RuntimeError()
        with self.assertRaises(RuntimeError):
            relay_one(self.db,send,fault)
        self.assertEqual(self.db.execute("SELECT sent FROM outbox").fetchone(),(0,))
        self.assertTrue(relay_one(self.db,send))
        self.assertFalse(relay_one(self.db,send))
        self.assertEqual(len(received),2)
        self.assertEqual(len(sink),1)

    def test_relay_send_failure_keeps_pending(self):
        self.run_bytes(packed(event("a")))
        def send(*_):
            raise OSError()
        with self.assertRaises(OSError):
            relay_one(self.db,send)
        self.assertEqual(self.db.execute("SELECT sent FROM outbox").fetchone(),(0,))


# tag::stopped-child[]
CHILD = """
import os, sys
from pipeline_store import import_path

def fault(stage):
    if stage == sys.argv[3]:
        os._exit(77)

import_path(sys.argv[1], sys.argv[2], "file", fault)
"""
# end::stopped-child[]


class DurableRecovery(unittest.TestCase):
    # tag::stopped-import[]
    def stop_and_resume(self, stage):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.jsonl"
            target = Path(folder) / "views.sqlite"
            source.write_bytes(packed(event("a", views=2),
                                      event("b", views=3)))
            child = subprocess.run(
                [sys.executable, "-B", "-c", CHILD,
                 str(source), str(target), stage],
                cwd=Path(__file__).parent, timeout=10)
            self.assertEqual(child.returncode, 77)

            db = connect(target)
            self.addCleanup(db.close)
            saved = report(db, "file")["handled"]
            self.assertEqual(saved, 1 if stage == "after-commit" else 0)
            total = "SELECT coalesce(sum(views), 0) FROM windows"
            self.assertEqual(db.execute(total).fetchone(), (2 * saved,))

            with source.open("rb") as lines:
                self.assertEqual(ingest(db, "file", lines), 2 - saved)
            self.assertEqual(db.execute(total).fetchone(), (5,))
            # end::stopped-import[]
            self.assertEqual(
                db.execute("SELECT count(*) FROM inbox").fetchone(), (2,))
            self.assertTrue(report(db, "file")["complete"])
            db.close()

    def test_process_death_after_effect(self):
        self.stop_and_resume("after-effect")

    def test_process_death_before_commit(self):
        self.stop_and_resume("before-commit")

    def test_process_death_after_commit(self):
        self.stop_and_resume("after-commit")

    def test_concurrent_duplicate_across_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path=Path(tmp)/"sink.sqlite"
            setup=connect(db_path);setup.close()
            gate=threading.Barrier(2)
            errors=[]
            def worker(name):
                db=None
                try:
                    db=connect(db_path)
                    gate.wait(timeout=5)
                    ingest(db,name,io.BytesIO(packed(event("same",views=7))))
                except Exception as exc:
                    errors.append(exc)
                finally:
                    if db: db.close()
            threads=[threading.Thread(target=worker,args=(name,)) for name in ("a","b")]
            for thread in threads: thread.start()
            for thread in threads: thread.join(timeout=10)
            self.assertFalse(any(t.is_alive() for t in threads))
            self.assertEqual(errors,[])
            db=connect(db_path)
            try:
                self.assertEqual(db.execute("SELECT sum(views) FROM windows").fetchone(),(7,))
                self.assertEqual(db.execute("SELECT status,count(*) FROM outcomes GROUP BY status ORDER BY status").fetchall(),[("applied",1),("duplicate",1)])
            finally: db.close()


class Extract(unittest.TestCase):
    def test_actual_public_api_staged_output(self):
        with tempfile.TemporaryDirectory() as tmp, loopback(API(None)) as port:
            path=Path(tmp)/"profiles.jsonl"
            export_profiles(port,path)
            rows=[json.loads(line) for line in path.read_bytes().splitlines()]
            self.assertEqual([row["id"] for row in rows],["user-a","user-b","user-c","user-d"])
            self.assertTrue(all(set(row)=={"id","username","bio"} for row in rows))

    def test_page_budget_preserves_previous_publication(self):
        with tempfile.TemporaryDirectory() as tmp, loopback(API(None)) as port:
            path=Path(tmp)/"profiles.jsonl"
            path.write_bytes(b"prior\n")
            with self.assertRaisesRegex(ValueError,"budget exhausted"):
                export_profiles(port,path,max_pages=1)
            self.assertEqual(path.read_bytes(),b"prior\n")
            self.assertEqual(list(Path(tmp).iterdir()),[path])

    def test_untrusted_continuations(self):
        for path in ("https://other/v1/users", "//other/v1/users", "/other",
                     "/v1/users#hi", "/v1/users?x=\n", "/v1/users?x=\\"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                require_page(path)

    def test_cycle(self):
        def fetch(_,path):
            return {"items": [],"next":path}
        with self.assertRaisesRegex(ValueError,"cycle"):
            list(pages(0,fetch=fetch))

    def test_wrong_projection(self):
        def fetch(*_):
            return {"items":[{"id":"a","username":"a","bio":None,"email":"secret"}],"next":None}
        with self.assertRaisesRegex(ValueError,"projection"):
            list(pages(0,fetch=fetch))

    def test_body_bound(self):
        with loopback(API(None)) as port:
            with self.assertRaisesRegex(ValueError,"too large"):
                fetch_page(port,"/v1/users?limit=2",max_body=1)


class TimePolicy(unittest.TestCase):
    def test_lateness_and_boundary(self):
        w=Windows()
        self.assertEqual(w.add(5,2),"admitted")
        self.assertEqual(w.add(65,3),"admitted")
        self.assertEqual(w.advance(60),[])
        self.assertEqual(w.add(59,4),"admitted")
        self.assertEqual(w.advance(70),[(0,6)])
        self.assertEqual(w.add(30,9),"late")
        self.assertEqual(w.advance(130),[(60,3)])
        self.assertEqual(w.pending,{})

    def test_boundary_and_capacity(self):
        w=Windows(capacity=1)
        self.assertEqual(w.add(59,1),"admitted")
        self.assertEqual(w.add(60,1),"capacity")
        self.assertEqual(w.advance(70),[(0,1)])
        self.assertEqual(w.add(60,1),"admitted")

    def test_regressing_watermark(self):
        w=Windows();w.advance(10)
        with self.assertRaises(ValueError): w.advance(9)

    def test_retry_schedule(self):
        t=[0.0];waits=[];calls=[]
        def sleep(delay):
            waits.append(delay);t[0]+=delay
        def call():
            calls.append(t[0])
            if len(calls)<4: raise Retryable()
            return "ok"
        self.assertEqual(retry(call,now=lambda:t[0],sleep=sleep,
                               fraction=lambda:.5,deadline=10),"ok")
        self.assertEqual(waits,[.5,1,2])

    def test_budget_and_nonretryable(self):
        calls=[]
        def fail():
            calls.append(1)
            raise Retryable()
        with self.assertRaisesRegex(RetryBudget,"deadline"):
            retry(fail,now=lambda:0,sleep=lambda _:self.fail("sleep"),
                  fraction=lambda:1,deadline=1)
        self.assertEqual(calls,[1])
        def reject(): raise ValueError()
        with self.assertRaises(ValueError):
            retry(reject,now=lambda:0,sleep=lambda _:self.fail("sleep"),
                  fraction=lambda:1,deadline=10)

    def test_attempt_exhaustion(self):
        calls=[]
        def fail():
            calls.append(1);raise Retryable()
        with self.assertRaisesRegex(RetryBudget,"attempts"):
            retry(fail,now=lambda:0,sleep=lambda _:None,
                  fraction=lambda:0,deadline=10,attempts=3)
        self.assertEqual(len(calls),3)

    def test_breaker_sequential_probe(self):
        circuit=Circuit()
        calls=[]
        def fail(): calls.append(1);raise Retryable()
        for now in (0,1):
            with self.assertRaises(Retryable): circuit.call(fail,now)
        with self.assertRaises(OpenCircuit): circuit.call(fail,10)
        self.assertEqual(len(calls),2)
        with self.assertRaises(Retryable): circuit.call(fail,11)
        with self.assertRaises(OpenCircuit): circuit.call(fail,20)
        self.assertEqual(circuit.call(lambda:"ok",21),"ok")
        self.assertIsNone(circuit.opened)


class QualityAndCDC(unittest.TestCase):
    def test_cohort_denominator_and_unknown_cardinality(self):
        cohort=ShapeCohort(frozenset({"id","v"}),frozenset({"note"}))
        self.assertIsNone(cohort.rate("id"))
        cohort.observe({"id":"a","v":1,"note":None})
        cohort.observe({"id":"b","unknown-a":1})
        cohort.observe({"id":"c","v":1,"unknown-b":1,"unknown-c":2})
        self.assertEqual(cohort.rate("id"),1)
        self.assertAlmostEqual(cohort.rate("v"),2/3)
        self.assertAlmostEqual(cohort.rate("note"),1/3)
        self.assertEqual(cohort.unknown_records,2)
        self.assertNotIn("unknown-b",cohort.present)
        with self.assertRaises(ValueError): cohort.rate("unknown-a")

    def test_null_bio_is_not_delete(self):
        p=Projection()
        self.assertEqual(p.apply("a",1,"r",{"bio":None}),"applied")
        self.assertIn("a",p.rows)
        self.assertEqual(p.apply("a",2,"d",None),"applied")
        self.assertNotIn("a",p.rows)

    def test_stale_snapshot_cannot_resurrect_deleted_row(self):
        p=Projection()
        p.apply("a",1,"r",{"bio":"old"})
        p.apply("a",3,"d",None)
        self.assertEqual(p.apply("a",2,"u",{"bio":"stale"}),"stale")
        self.assertEqual(p.apply("a",3,"d",None),"repeat")
        self.assertNotIn("a",p.rows)
        p.apply("a",4,"c",{"bio":"new"})
        self.assertEqual(p.rows["a"],{"bio":"new"})

    def test_conflicting_position(self):
        p=Projection()
        p.apply("a",1,"r",{"bio":"first"})
        with self.assertRaisesRegex(ValueError,"conflicting position"):
            p.apply("a",1,"u",{"bio":"second"})
        self.assertEqual(p.rows["a"],{"bio":"first"})

    def test_reject_malformed_change(self):
        p=Projection()
        for op,after in (("d",{"bio":None}),("u",None),("t",None),
                         ("u",{"bio":3})):
            with self.subTest(op=op),self.assertRaises(ValueError):
                p.apply("a",1,op,after)
        self.assertEqual(p.rows,{})


if __name__ == "__main__":
    unittest.main()
