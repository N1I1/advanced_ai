import copy
import json
import random
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from src.review_system.board import Blackboard
from src.review_system.data import task_data
from src.review_system.collection import CONFIG, choose, frozen_policy
from src.review_system.provider import RequestGate, QuotaExceeded, load_config, output_limit


class CollectionTests(unittest.TestCase):
    def test_frozen_mask_seed_and_compatibility(self):
        cfg=load_config(CONFIG)
        p=frozen_policy(cfg)
        a,d=choose(p,[0.0]*80,[True,False]*4,.4,42,"A",1)
        self.assertTrue(a%2==0)
        self.assertAlmostEqual(sum(d["action_probabilities"]),1)
        self.assertEqual((a,d),choose(p,[0.0]*80,[True,False]*4,.4,42,"A",1))
        self.assertFalse(any(x.requires_grad for x in p.online.parameters()))
        self.assertEqual([output_limit(cfg["api"],t,r) for t,r in [("strong","writing"),("weak","summary"),("strong","judge")]], [16000,9000,16000])

    def test_revision_and_batch_quote_failures(self):
        cfg=load_config(CONFIG)
        b=Blackboard(*task_data(Path(cfg["dataset"]),"train",0),cfg)
        ids=list(b.papers)[:2]
        b.put("review",dict(review="the model",cited_paper_ids=[]),"writing.weak",[])
        ctx=b.context("writing",["review"])
        self.assertEqual(ctx["revision_control"]["word_count_difference"],2-b.rules["target_words"])
        with self.assertRaises(ValueError) as err:
            b.apply("summary","summary.weak",ids,{"summaries":[dict(paper_id=i,claims=[
                dict(claim_id=i, paper_id=i,evidence_quote="impossible string")]) for i in ids]})
        for i in ids:
            self.assertIn(i,str(err.exception))
            self.assertNotIn(i,b.items)
        self.assertNotIn("count_words",cfg["tools"]["writing"])

    def test_quota_stops_queued_request(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            gate=RequestGate(1)
            def fail(*args,**kwargs):
                time.sleep(.03)
                raise ValueError("insufficient quota")
            def run(_):
                try:
                    gate.send(None,1,root/"quota.json",root,"credential")
                except (ValueError,QuotaExceeded) as e:
                    return type(e)
            with patch("urllib.request.urlopen",side_effect=fail) as connect, ThreadPoolExecutor(2) as workers:
                errors=list(workers.map(run,range(2)))
                self.assertCountEqual(errors,[QuotaExceeded,ValueError])
                self.assertEqual(connect.call_count,1)
