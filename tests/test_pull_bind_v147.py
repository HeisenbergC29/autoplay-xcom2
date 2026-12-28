"""#522. Conditional control after displacement, including the actual Aid selection and receipt reader."""
import os
from types import SimpleNamespace as NS
import unittest

import test_aid_exposure_v94 as aid
import test_pull_control_facts as pull
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_ui_gating import function_body


class LinkTests(unittest.TestCase):
    """Use the installed-ability stack without collecting the older tests twice."""

    def setUp(self):
        """Install the stock pull and target effects under the observed S9 ability IDs."""
        self.fixture = f = pull.PullControlFactsTests()
        f.setUp()
        self.uc = f.uc
        self.opener, self.hold = pull.pull_template(), pull.bind_template()
        self.pull_state = f.install(64264,self.opener)
        self.control = f.install(64257,self.hold)

    def opener_row(self):
        """Require a current read and preserve the independent displacement evidence."""
        ok, rows = self.fixture.read()
        self.assertTrue(ok)
        self.assertEqual((1,1),self.fixture.fact(rows[0],"Effect"))
        return rows[0]

    def test_installed_identity(self):
        """Only a verified different stored name rules out a collision with the requested ability."""
        unrelated = self.fixture.install(64270,None)
        for stored,gate in (("BindSustained","declared"),("Bind","link_duplicate"),("","link_unverified")):
            with self.subTest(stored=stored):
                unrelated.GetMyTemplateName.return_value = stored
                row = self.opener_row()
                self.assertEqual(gate,row.gate)
                self.assertEqual(64257 if gate=="declared" else 0,row.followup)
        unrelated.GetMyTemplateName.return_value = "BindSustained"
        unrelated.OwnerStateObject.ObjectID = 999
        self.assertEqual("link_unverified",self.opener_row().gate)

    def test_native_link_with_incomplete_roster(self):
        """One opaque unrelated row no longer hides a confirmed installed slot or a duplicate."""
        extra = self.fixture.install(64270,None)
        enemy = self.fixture.fixture.enemy
        enemy.FindAbility.return_value = NS(ObjectID=64257)
        row = self.opener_row()
        self.assertEqual(("declared",64257),(row.gate,row.followup))
        enemy.FindAbility.assert_called_once_with("Bind")
        enemy.FindAbility.return_value = NS(ObjectID=64270)
        self.assertEqual("link_unverified",self.opener_row().gate)
        enemy.FindAbility.return_value = NS(ObjectID=64257)
        extra.GetMyTemplateName.return_value = "Bind"
        self.assertEqual("link_duplicate",self.opener_row().gate)

    def test_capture_and_clear(self):
        """Check parallel rows and the exact six-output reset used on a stale read."""
        history = self.fixture.fixture.history
        outputs = [UCArray() for _ in range(8)]
        self.assertTrue(self.uc["ReadUnitAbilities"](history,42,11,21,*outputs))
        ids,names,_,_,facts = outputs[:5]
        templates,verified,gates = UCArray(),UCArray(),UCArray()
        capture = self.uc["CapturePullTemplates"]
        self.assertTrue(capture(history,42,21,ids,names,facts,templates,verified,gates))
        self.assertEqual(["GetOverHere","Bind"],verified)
        self.assertEqual(["control_absent","declared"],gates)
        self.assertFalse(capture(history,41,21,ids,names,facts,templates,verified,gates))
        rows = [UCArray([1,2]) for _ in range(6)]
        self.uc["ClearPullFacts"](*rows)
        self.assertEqual([[]]*6,rows)

    def test_control_pair(self):
        """An unknown target effect can conceal an absent declaration, never confirm one."""
        pair = self.uc["ControlPairGate"]
        self.assertEqual("control_unknown",pair(self.hold,"","",True))
        self.assertEqual("control_absent",pair(self.hold,"","",False))
        self.assertEqual("bound_missing",pair(self.hold,"","declared",False))
        self.assertEqual("sustain_missing",pair(self.hold,"declared","",False))
        self.assertEqual("declared",pair(self.hold,"declared","declared",True))

    def test_missing_matching_template(self):
        """A known name never substitutes for the actual status, cost or installed item."""
        self.control.GetMyTemplate.return_value = None
        row = self.opener_row()
        self.assertEqual(("link_unloaded",0),(row.gate,row.followup))
        self.control.GetMyTemplate.return_value = self.hold
        self.control.ObjectID = 64258
        self.assertEqual("link_unverified",self.opener_row().gate)
        self.control.ObjectID = 64257
        self.control.GetMyTemplateName.return_value = "Wrong"
        self.assertEqual("link_unverified",self.opener_row().gate)

    def test_immediate_resolution(self):
        """Differentiate absent, ambiguous, wrong-source and self-referencing activations."""
        for gate,effects in (
                ("immediate_absent",[]), ("immediate_unknown",[pull.immediate(),pull.immediate()]),
                ("immediate_source",[pull.immediate(ActivateAbilityOnTarget=True)]),
                ("immediate_target",[pull.immediate(EffectTargetOnly=False)]),
                ("immediate_callback",[pull.immediate(EffectAddedFn=None)]),
                ("immediate_name",[pull.immediate("")]), ("link_absent",[pull.immediate("Absent")]),
                ("link_self",[pull.immediate("GetOverHere")])):
            with self.subTest(reason=gate):
                self.opener.AbilityTargetEffects[:] = [pull.pull_effect(),*effects]
                row = self.opener_row()
                self.assertEqual((gate,0),(row.gate,row.followup))
                self.assertEqual((0,2 if gate in ("immediate_absent","link_absent") else 0),
                                 self.fixture.fact(row,"ChainedControl"))

    def test_miss_and_chance(self):
        """A conditional effect or a callback on a miss cannot certify defensive control."""
        hit = self.uc["OnHitOnly"]
        self.assertTrue(hit(pull.immediate(ApplyChance=100)))
        for args in (dict(bApplyOnHit=False),dict(bApplyOnMiss=True),dict(ApplyChance=50),
                     dict(ApplyChanceFn=object()),dict(TargetConditions=UCArray([object()]))):
            with self.subTest(args=args):
                immediate = pull.immediate(**args)
                self.assertFalse(hit(immediate))
                self.opener.AbilityTargetEffects[1] = immediate
                row = self.opener_row()
                self.assertEqual(("immediate_hit",64257),(row.gate,row.followup))
                self.assertEqual((0,0),self.fixture.fact(row,"ChainedControl"))

    def test_status_and_sustain(self):
        """Differentiate a changed status from a damaged cleanup or missing continuation."""
        for gate,status,sustain in (
                ("bound_mobility",pull.bound(m_aStatChanges=UCArray()),pull.sustained()),
                ("bound_callback",pull.bound(EffectAddedFn=None),pull.sustained()),
                ("bound_hit",pull.bound(ApplyChance=40),pull.sustained()),
                ("sustain_hit",pull.bound(),pull.sustained(bApplyOnMiss=True)),
                ("sustain_cleanup",pull.bound(),pull.sustained(EffectsToRemoveFromTarget=UCArray())),
                ("sustain_name",pull.bound(),pull.sustained(SustainedAbilityName=""))):
            with self.subTest(reason=gate):
                self.hold.AbilityTargetEffects[:] = [status,sustain]
                row = self.opener_row()
                self.assertEqual((gate,64257),(row.gate,row.followup))
                self.assertEqual((0,0),self.fixture.fact(row,"ChainedControl"))

    def test_point_grant(self):
        """Check count, type, application conditions and the bounded shooter list independently."""
        price = self.uc["PullPointGate"]
        self.assertEqual("declared",price(self.opener))
        for gate,grants in (("grant_unknown",[None]),("grant_missing",[]),
                            ("grant_ambiguous",[pull.grant(),pull.grant()]),
                            ("grant_point",[pull.grant(PointType="standard")]),
                            ("grant_point",[pull.grant(NumActionPoints=0)]),
                            ("grant_conditional",[pull.grant(bApplyOnlyWhenOut=True)]),
                            ("grant_conditional",[pull.grant(SkipWithEffect=UCArray(["Blocked"]))]),
                            ("grant_unknown",[pull.grant()]*33)):
            with self.subTest(reason=gate):
                self.opener.AbilityShooterEffects[:] = grants
                self.assertEqual(gate,price(self.opener))

    def test_point_cost(self):
        """A dedicated grant does not prove a compatible cost or an automatic follow-up hit."""
        price = self.uc["BindCostGate"]
        self.assertEqual("declared",price(self.hold))
        for gate,costs in (("cost_shape",[]),("cost_shape",[pull.bind_cost()]*2),
                           ("cost_amount",[pull.bind_cost(iNumPoints=2)]),
                           ("cost_amount",[pull.bind_cost(bAddWeaponTypicalCost=True)]),
                           ("cost_point",[pull.bind_cost(AllowedTypes=UCArray(["standard"]))])):
            with self.subTest(reason=gate):
                self.hold.AbilityCosts[:] = costs
                self.assertEqual(gate,price(self.hold))
        self.hold.AbilityCosts[:] = [pull.bind_cost()]
        self.hold.AbilityToHitCalc = None
        self.assertEqual("control_aim",self.opener_row().gate)


class AidChainTests(unittest.TestCase):
    """Run installed templates through Aid scoring, the timing comparison, marker and log analysis."""

    def setUp(self):
        """A 20-defense caster and one reaction-capable hostile with a separate aimed pull."""
        self.scene = s = aid.AidExposureTests()
        s.setUp()
        self.f = f = s.fx
        f.aid.GetSourceWeapon = lambda:NS(GetMyTemplate=lambda:NS(AidProtocolBonus=0))
        s.install(103,pull.template("OtherAbility"),f.aim)
        s.install(104,pull.template("Reaction"),NS(Class="X2AbilityToHitCalc_StandardAim",
                  bGuaranteedHit=False,bIndirectFire=False,bMultiTargetOnly=False,bReactionFire=True))
        self.extra = f.objects[103]
        self.extra.GetMyTemplate.return_value = None

    def choose(self,score):
        """Compare a real retained path with the caster's legal action and collect the frozen marker."""
        slot,value = aid.scan_support(self.f)
        self.assertEqual(0,slot)
        self.assertAlmostEqual(score,value)
        self.assertFalse(self.f.choose(score=value)[0])
        kind,details = self.f.records[-1]
        self.assertEqual("aid_timing",kind)
        return details

    @staticmethod
    def report(details):
        """Attach evidence only to the same decision. Do not include an enemy result."""
        receipt = "kind=action|unit=11|ability=AidProtocol|ability_id=99|target=12|accepted=True"
        raw = "\n".join((record(1,"start","revision=mission-report-v147"),
                         record(2,"decision","history=2|turn=1"),record(3,"chosen",receipt),
                         record(4,"marker","kind=aid_timing|details="+details)))
        return raw

    @staticmethod
    def analyze(raw):
        """Use the production parser and human summary over a complete recording fragment."""
        data = LOG.analyze_logs([("Launch.log",raw)])
        decision = data["sessions"][0]["decision_evidence"]["decisions"][0]
        return decision,LOG.human_summary(data)

    def test_independent_unloaded_template(self):
        """A stored non-colliding name restores the 4.8 difference exactly once per position."""
        details = self.choose(37.2)
        row,summary = self.analyze(self.report(details))
        comparison = row["pull_control"]
        self.assertEqual((20,"unverified"),(comparison["defense"],comparison["readiness"]))
        self.assertEqual([("origin",21,101,102,7.2),("end",21,101,102,7.2)],
                         [(s["position"],s["enemy"],s["pull"],s["bind"],s["control_value"])
                          for s in comparison["samples"]])
        self.assertIn("gate=declared control=7.2 readiness=unverified",summary)
        self.assertNotEqual("matched_result",row["status"])

    def test_incomplete_contact_preserves_order(self):
        """Without a known reaction the uncertain contact still vetoes reordering."""
        self.f.enemy.Abilities.pop()
        self.assertEqual(37.2,aid.scan_support(self.f)[1])
        self.assertFalse(self.f.choose()[0])
        self.assertEqual("incomplete_contacts",self.scene.t.Reason)
        self.assertNotIn("pull_history=",self.f.records[-1][1])

    def test_rejected_cost_preserves_link(self):
        """A verified target status alone cannot spend a point of the wrong type."""
        self.scene.hold.AbilityCosts[:] = [pull.bind_cost(AllowedTypes=UCArray(["standard"]))]
        row,_ = self.analyze(self.report(self.choose(32.4)))
        s = row["pull_control"]["samples"][0]
        self.assertEqual(("cost_point",102,None,2.4),(s["gate"],s["linked_ability"],s["bind"],s["control_value"]))

    def test_duplicate_preserves_displacement(self):
        """A collision yields a distinct diagnostic with no invented second ability ID."""
        self.extra.GetMyTemplateName.return_value = "RenamedHold"
        row,_ = self.analyze(self.report(self.choose(32.4)))
        s = row["pull_control"]["samples"][0]
        self.assertEqual(("link_duplicate",None,None),(s["gate"],s["linked_ability"],s["bind"]))

    def test_later_results_do_not_repair_a_forecast(self):
        """Keep a miss, later control and next-turn damage out of the decision-time evidence."""
        self.extra.GetMyTemplateName.return_value = ""
        raw = self.report(self.choose(32.4))
        before = self.analyze(raw)[0]["pull_control"]
        self.assertEqual("link_unverified",before["samples"][0]["gate"])
        for i,(turn,ability,hit) in enumerate(((1,"GetOverHere","Miss"),(2,"GetOverHere","Success"),
                                               (2,"Bind","Success"),(3,"BindSustained","Success")),5):
            raw += "\n" + record(i,"result",f"history={i}|turn={turn}|source=21|target=12|"
                                   f"source_scope=visible_enemy|ability={ability}|hit=eHit_{hit}")
        self.assertEqual(before,self.analyze(raw)[0]["pull_control"])

    def test_other_recipient(self):
        """Match a real redirected cast to its separate control sample."""
        f = self.f
        f.mover.TileLocation = 20
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.aid.ref(11)))
        self.scene.t.RememberMove(f.source, UCArray([0,1]),21,"possible")
        f.source.ActionPoints.pop()
        self.assertEqual(1,f.choose(remember=False,score=30)[2])
        raw = self.report(f.records[-1][1]).replace("target=12","target=11")
        sample = self.analyze(raw)[0]["pull_control"]["samples"][0]
        self.assertEqual(("other",11,7.2),(sample["position"],sample["recipient"],sample["control_value"]))

    def test_reject_stale_mixed_or_corrupt(self):
        """An old revision or contradictory receipt cannot borrow current evidence."""
        raw = self.report(self.choose(37.2))
        for old,new in (("v147","v146"),("pull_history=2","pull_history=3"),("pull_cast=99","pull_cast=98"),
                        ("ability=AidProtocol","ability=StandardShot"),("target=12","target=11"),
                        ("origin_chain=declared","origin_chain=unknown"),("origin_link=102","origin_link=0"),
                        ("origin_bind=102","origin_bind=0"),("origin_control_value=7.2","origin_control_value=nan"),
                        ("end_enemy=21","end_enemy=22"),("other_pull=0","other_pull=0 other_link=102"),
                        ("end_enemy=21","end_enemy=21 end_enemy=21"),("pull_ready=unverified","pull_ready=yes")):
            with self.subTest(field=old):
                self.assertIn(old,raw)
                self.assertNotIn("pull_control",self.analyze(raw.replace(old,new))[0])
        duplicate = raw.splitlines()[-1].replace("seq=4","seq=5")
        self.assertNotIn("pull_control",self.analyze(raw+"\n"+duplicate)[0])

    def test_moved_and_redirected(self):
        """Retain the original recipient separately from the redirected cast or proposed mover."""
        match = LOG.EVIDENCE.matches_aid_proposal
        fields = dict(order="2",source="11",recipient="12",other="13",pull_cast="99",route_estimate="True")
        choice = dict(kind="action",ability="AidProtocol",ability_id=99,unit=11,target=13)
        self.assertTrue(match(fields,choice))
        self.assertFalse(match(fields,dict(choice,target=12)))
        fields["order"] = "1"
        self.assertTrue(match(fields,dict(kind="move",unit=12,move_planner="mission")))
        self.assertFalse(match(fields,dict(kind="move",unit=11,move_planner="mission")))
        self.assertEqual("",self.scene.capture().DescribePull("other",999,""))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativePullTests(unittest.TestCase):
    """Verify the SDK contracts behind the conditional relationship, independently of v94."""

    def test_stored_identity_and_immediate_recipient(self):
        """The native lookup matches the saved name before checking the live cache and primary target."""
        read = aid.AidSDKTests.read
        self.assertIn("return m_TemplateName",function_body(read("XComGameState_Ability"),"GetMyTemplateName"))
        self.assertIn("AbilityState.GetMyTemplateName() == AbilityTemplateName",read("XComGameState_Unit"))
        immediate = read("X2Effect_ImmediateAbilityActivation")
        for token in ("ActivateAbilityOnTarget=false","EffectTargetOnly=true","EffectAddedFn=TriggerAssociatedEvent"):
            self.assertIn(token,immediate)
        activate = function_body(read("XComGameState_Effect"),"OnFireImmediateAbility")
        for token in ("EffectTemplate.ActivateAbilityOnTarget ? EffectTargetUnit : EffectSourceUnit",
                      "FireAbilityUnit.FindAbility(EffectTemplate.AbilityName)", "AvailableCode == 'AA_Success'",
                      "PrimaryTarget.ObjectID == EffectTargetUnit.ObjectID"):
            self.assertIn(token,activate)

    def test_grant_cost_and_sustained(self):
        """Verify disjoint source grant, immediate target effects and a separately triggered continuation."""
        source = aid.AidSDKTests.read("X2Ability_Viper")
        opener = function_body(source,"CreateGetOverHereAbility")
        hold = function_body(source,"CreateBindAbility")
        later = function_body(source,"CreateBindSustainedAbility")
        self.assertIn("ActionPointsEffect.NumActionPoints = 1",opener)
        self.assertIn("Template.AddShooterEffect(ActionPointsEffect)",opener)
        self.assertIn("ActionPointCost.iNumPoints = 1",hold)
        self.assertIn("ActionPointCost.bConsumeAllPoints = true",hold)
        self.assertIn("AllowedTypes.AddItem(class'X2CharacterTemplateManager'.default.GOHBindActionPoint)",hold)
        self.assertIn("EffectsToRemoveFromTarget.AddItem(BoundEffect.EffectName)",hold)
        self.assertIn("X2AbilityTrigger_SustainedEffect",later)
        self.assertNotIn("Viper_Bind_BaseDamage",opener)
        for stage in (hold,later):
            self.assertIn("Viper_Bind_BaseDamage",stage)
