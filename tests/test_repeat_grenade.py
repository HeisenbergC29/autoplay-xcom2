"""Execute repeat-hit memory, installed throw geometry, blue-route and score comparisons.

Only the native state, cache and visibility boundary use controlled data. No
mission log drives the planner. The first caster is absent from the next turn.
"""
from pathlib import Path
import os
import re
from types import SimpleNamespace as NS
import unittest

import test_controlled_grenade_threat as grenade
import test_recorder_native_damage as native
from test_damage_visibility import direct_hit
from test_detonation_escape import CONTROLLER, PLANNER
from test_live_unit_stats import UCArray
from test_pending_detonation import Tile, ref
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from decision_flow import decision_flow
from test_ui_gating import function_body
from uc_math import load_uc_function

SOURCE = (CLASSES / "APX_RepeatGrenadeRisk.uc").read_text()
RECORDER = (CLASSES / "APX_MissionRecorder.uc").read_text()
THROWN = "TELT_ThrownGrenadeEffects"


def bind_memory(history, view=None):
    """Bind the UC methods to one object, translating only native types and output arguments."""
    obj = NS(Victims=UCArray(), LastFrame=None, ImpactIndex=-1, LastTurn=-1, World=object())
    env = dict(M=obj, XCOMHISTORY=history, Max=max, INDEX_NONE=-1,
               TELT_ThrownGrenadeEffects=THROWN, eTeam_XCom="XCom",
               eInterruptionStatus_Interrupt="interrupt", eReturnType_Reference="reference",
               XComGameState_Player=lambda player: player, NewView=lambda:view,
               XComGameStateContext_Ability=lambda c:c if c.kind=="ability" else None)
    env["MatchesDamageAction"] = compile_fragment("matches", "Damage,TargetID",
        function_body(RECORDER, "MatchesDamageAction"), env)
    fields = "ObservedHistory|ObservedWorld|LastFrame|StartIndex|BattleID|PlayerID|LastTurn|Victims|ImpactIndex|Forecast|Delayed"
    for name,args in (("DirectItem","Target,Context"), ("ReadImpact","Delta"), ("ReadLastThrow","CurrentIndex"),
                      ("Refresh","OwnerID,CurrentTurn,CurrentIndex,CurrentStart,CurrentBattle"),
                      ("IsCurrent",""), ("Prepare","Observer,Visible,Hazards"),
                      ("ReadExposure","Soldier,Destination")):
        body = function_body(SOURCE,name)
        body = re.sub(r"\b(" + fields + r")\b",r"M.\1",body).replace(chr(96)+"XWORLD","M.World")
        body = body.replace("class'APX_MissionRecorder'.static.", "")
        body = body.replace("new(self) class'APX_ControlledGrenadeThreat'", "NewView()")
        body = body.replace("for (Index = Target.DamageResults.Length - 1; Index >= Max(0, Target.DamageResults.Length - 8); --Index)",
                            "for Index in range(Target.DamageResults.Length - 1, Max(0, Target.DamageResults.Length - 8) - 1, -1)")
        body = body.replace("for (Index = CurrentIndex; Index >= First; --Index)",
                            "for Index in range(CurrentIndex, First - 1, -1)")
        body = body.replace("foreach Delta.IterateByClassType(class'XComGameState_Unit', Target)",
                            "for Target in Delta.ChangedUnits")
        body = body.replace("if (++Visited > 64)", "Visited += 1; if (Visited > 64)")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(M.PlayerID, Visible, Delta.HistoryIndex);",
                            "Visible = M.ObservedHistory.visible_at(M.PlayerID, Delta.HistoryIndex);")
        if name=="ReadImpact":
            body="Visited = ItemID = 0;" + body
        if name=="Refresh":
            body="CurrentFrame = none;" + body
        if name=="ReadExposure":
            body="Before = After = Impact = -1;" + re.sub(r"return (.*?);",r"return (\1,Before,After,Impact);",body)
        env[name] = compile_fragment(name,args,body,env)
        setattr(obj,name,env[name])
    return obj


def impact(history, index, targets=(11,12), caster=80, turn=5, visible=True):
    """Commit a single native action with distinct target references and individual deltas."""
    ctx = native.NativeContext("ability",caster,extra=targets)
    ctx.InputContext.AbilityTemplateName = "RenamedThrow"
    units = []
    for identity in targets:
        hit = direct_hit(ctx,identity,caster)
        hit.SourceEffect.EffectRef.LookupType = THROWN
        hit.SourceEffect.EffectRef.ApplyOnTickIndex = -1
        soldier = native.unit(identity,owner=1,results=[hit])
        soldier.GetTeam = lambda:"XCom"
        soldier.IsCivilian = lambda:False
        units.append(soldier)
    history.put(index,ctx,units,objects=[NS(ObjectID=1,PlayerTurnCount=turn)])
    history.visibility[index] = (caster,) if visible else ()
    return units


class RepeatMemoryTests(unittest.TestCase):
    """Verify event identity, observation limits and lifetime without an active recorder."""

    def setUp(self):
        """Start enabled control on the last decision before an enemy turn."""
        self.history=native.History()
        self.memory=bind_memory(self.history)
        self.memory.Refresh(1,5,10,0,9)

    def advance(self, turn=6, index=12, battle=9, start=0):
        """Commit a new own decision and advance the actual witness."""
        self.history.put(index,native.NativeContext("other"),[])
        self.memory.Refresh(1,turn,index,start,battle)

    def test_only_one_frame_item_and_two_distinct_targets(self):
        """Do not combine actors, targets, item identities, ticks or partial observations."""
        for case in ("duplicate","separate","item","actor","ability","tick","no_hit","immune",
                     "friendly","masked","not_thrown","interrupt","old_turn","other_context","gap","ok"):
            with self.subTest(case=case):
                self.setUp()
                group=impact(self.history,11,visible=case!="masked",turn=4 if case=="old_turn" else 5)
                hit=group[1].DamageResults[0]
                if case=="duplicate":
                    group[0].DamageResults.AddItem(group[0].DamageResults[0])
                    group[1].ObjectID=11
                if case=="separate":
                    impact(self.history,11,(11,))
                    impact(self.history,12,(12,))
                if case=="item": hit.SourceEffect.ItemStateObjectRef=ref(97)
                if case=="actor": hit.SourceEffect.SourceStateObjectRef=ref(90)
                if case=="ability": hit.SourceEffect.AbilityStateObjectRef=ref(45)
                if case=="tick": hit.SourceEffect.EffectRef.ApplyOnTickIndex=0
                if case=="no_hit": hit.DamageAmount=0
                if case=="immune": hit.bImmuneToAllDamage=True
                if case=="friendly": group[1].GetAssociatedPlayerID=lambda:2
                if case=="not_thrown": hit.SourceEffect.EffectRef.LookupType="other"
                if case=="interrupt": hit.Context.InterruptionStatus="interrupt"
                if case=="other_context": hit.Context=native.NativeContext("ability",80,extra=(11,12))
                if case=="gap": self.history.frames.pop(11)
                self.advance(index=13 if case=="separate" else 12)
                self.assertEqual([11,12] if case=="ok" else [],self.memory.Victims)
                self.assertEqual(11 if case=="ok" else -1,self.memory.ImpactIndex)

    def test_newest_group_must_expire_after_one_own_turn(self):
        """Only the last common throw survives and a same-turn decision never rescans it."""
        impact(self.history,11,(11,14))
        impact(self.history,12,(11,12,13))
        self.advance(index=13)
        self.assertEqual((12,[11,12,13]),(self.memory.ImpactIndex,self.memory.Victims))
        self.advance(index=14)
        self.assertEqual([11,12,13],self.memory.Victims)
        self.assertEqual([(1,12)],self.history.visibility_reads)
        self.advance(turn=7,index=15)
        self.assertFalse(self.memory.Victims)
        self.assertTrue(self.memory.IsCurrent())

    def test_invalid_epoch_off_and_no_replay(self):
        """OFF discards the object. A rewind, replaced world, frame or mission starts empty."""
        for change in ("off","rewind","world","frame","battle","start","skipped","player","history"):
            with self.subTest(change=change):
                self.setUp()
                impact(self.history,11)
                self.advance()
                self.assertTrue(self.memory.Victims)
                if change=="off": self.memory=bind_memory(self.history)
                if change=="rewind": self.history.current=11
                if change=="world": self.memory.World=object()
                if change=="frame": self.history.put(12,native.NativeContext("other"),[])
                if change=="history":
                    self.memory.Refresh.__globals__["XCOMHISTORY"]=native.History()
                self.memory.Refresh(3 if change=="player" else 1,8 if change=="skipped" else 6,
                                    self.history.current,2 if change=="start" else 0,10 if change=="battle" else 9)
                self.assertFalse(self.memory.Victims)
        self.assertIn("RepeatRisk = none;",function_body(CONTROLLER,"StopAutoplay"))

    def test_gap_and_suffix_bounds(self):
        """Do not search old turns or a ninth result, and accept a shield-only direct impact."""
        actors=impact(self.history,11)
        ctx=self.history.frames[11].GetContext()
        hit=actors[0].DamageResults[0]
        hit.DamageAmount,hit.ShieldHP=0,2
        self.assertEqual(43,self.memory.DirectItem(actors[0],ctx))
        actors[0].DamageResults.extend([native.hit(ctx)]*8)
        self.assertEqual(0,self.memory.DirectItem(actors[0],ctx))
        impact(self.history,11)
        for i in range(12,171):
            self.history.put(i,native.NativeContext("other"),[])
        self.history.transition_reads.clear()
        self.advance(index=171)
        self.assertFalse(self.memory.Victims)
        self.assertNotIn(11,self.history.transition_reads)
        self.assertEqual(162,len(self.history.transition_reads))


def bind_movement(fx):
    """Run the actual scoring, path gates and comparison, unpacking UC out parameters."""
    env=dict(fx.native.env, FMax=max, FMin=min, eStat_HP="eStat_HP", eStat_ShieldHP="eStat_ShieldHP",
             IsSupportedAdvanceDestination=load_uc_function(CLASSES/"APX_MissionPlanner.uc",
                                                          "IsSupportedAdvanceDestination"))
    env["RepeatGrenadeScore"]=compile_fragment("RepeatGrenadeScore",
        "BaseScore,SharedBefore,SharedAfter,Health,LostAttack,Cost,ExtraRisk",
        function_body(PLANNER,"RepeatGrenadeScore"),env)
    body = function_body(PLANNER,"CheckRepeatRoute")
    body = body.replace("Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);",
                        "Origin, MaxCost = Cache.GetCacheOriginAndMaxCost();")
    body = re.sub(r"\s*\|\| !CheckSupportedBlueSteps\((.*?), Reason\)\)",
                  r") return false; Safe, Reason = CheckSupportedBlueSteps(\1); if (!Safe)",body)
    body = body.replace("if (!CheckTimedObjectPath(Soldier, Path, ExtraRisk, Concealment, CoverChecks, ExplosionSnapshot, Reason))",
        "Safe, ExtraRisk, Concealment, CoverChecks, Reason, Step = CheckTimedObjectPath(Soldier, Path, Concealment, CoverChecks, True); if (!Safe)")
    body = "Cost = ExtraRisk = 0.0;" + re.sub(r"return ([^;]*);",
        r"return (\1,Cost,ExtraRisk,Reason,Concealment,CoverChecks);",body)
    env["CheckRepeatRoute"]=compile_fragment("check",
        "Soldier,Visualizer,Path,StartSupport,PairRisk,Concealment,CoverChecks",body,env)
    body=function_body(PLANNER,"CompareRepeatGrenadeMove")
    body=body.replace("if (Path.Length < 2 || !PairRisk.ReadExposure(Soldier, Path[Path.Length - 1], Before, After, Impact))",
        "if (Path.Length < 2) return BaseScore; Found, Before, After, Impact = PairRisk.ReadExposure(Soldier, Path[-1]); if (!Found)")
    body=re.sub(r"else if \(CheckRepeatRoute\((.*?), ExplosionSnapshot, Cost, ExtraRisk, Reason\)\)",
        r"else { Safe, Cost, ExtraRisk, Reason, Concealment, CoverChecks = CheckRepeatRoute(\1); if (Safe)",body,flags=re.S)
    body=body.replace("MoveDiagnostic = MoveDiagnostic @", "} MoveDiagnostic = MoveDiagnostic @")
    body=re.sub(r"return (BaseScore|Result);",r"return (\1,MoveDiagnostic,CoverChecks);",body)
    compare=compile_fragment("compare",
        "PairRisk,Soldier,Visualizer,Path,BaseScore,AttackNow,AttackAfter,StartSupport,CurrentRisk,EndRisk,Concealment,CoverChecks,MoveDiagnostic=''",
        body,env)
    decision=function_body(CONTROLLER,"MakeDecision")
    start=decision.index("if (bCandidateMove\n            && TraceCandidateMove(")
    stop=decision.index("if (bCandidateMove && DeferredBudgetPrefix",start)
    choose=compile_fragment("Select","UnitState,CandidatePath,Score,BestScore",
        "bCandidateMove = true; iCandidateEmergencyRoute = 0;" + decision[start:stop] +
        "return bMissionMoveAccepted;", dict(env,TraceCandidateMove=lambda *_:True))
    return env,compare,choose


class RepeatDecisionTests(unittest.TestCase):
    """Use a prior shared throw, a different visible caster and the two Trainyard proposals."""

    def setUp(self):
        """Fixture with stock-scale renamed equipment, independent previous caster and two paths."""
        self.fx=fx=grenade.ControlledGrenadeTests()
        fx.setUp()
        fx.caster.controlled=False
        fx.caster.TileLocation=Tile(19,54,1)
        fx.grenade.iRange,fx.grenade.iRadius,fx.grenade.BaseDamage.Damage=12,4,4
        self.one=fx.victim
        self.one.TileLocation=Tile(14,51,1)
        self.one.GetCurrentStat=lambda stat:10 if stat=="eStat_HP" else 0
        self.one.ActionPoints=UCArray(["standard","standard"])
        self.one.NumActionPointsForMoving=lambda:2
        self.two=fx.native.soldier(12,Tile(12,50,1),ap=2,hp=11)
        self.two.UnitSize=1
        self.middle=Tile(15,50,1)
        self.end=Tile(17,48,1)
        self.second_end=Tile(12,56,1)
        fx.native.route_cache(self.one,(self.end,4,self.middle))
        fx.native.route_cache(self.two,(self.second_end,6,Tile(12,53,1)))
        self.timeline=native.History()
        self.timeline.put(40,native.NativeContext("other"),[])
        self.memory=bind_memory(self.timeline,fx.view)
        self.memory.Refresh(1,5,40,0,9)
        impact(self.timeline,41,caster=80)
        self.timeline.put(42,native.NativeContext("other"),[])
        self.memory.Refresh(1,6,42,0,9)
        fx.history.GetGameStateFromHistory=self.timeline.GetGameStateFromHistory
        self.delayed=NS(ReadDelayedRisk=lambda _:(0,0,0,1))
        self.prepare()
        self.env,self.compare,self.choose=bind_movement(fx)

    def prepare(self):
        """Use the current installed item only for visible current contacts."""
        self.memory.Prepare(self.one,self.fx.refs,self.delayed)

    def rank(self, second=False, base=30, best=42, now=0, after=0, cover=48):
        """Offer a previously built path to the comparison and real controller acceptance gate."""
        soldier=self.two if second else self.one
        path=UCArray([soldier.TileLocation,Tile(12,53,1) if second else self.middle,
                      self.second_end if second else self.end])
        score,detail,left=self.compare(self.memory,soldier,soldier.GetVisualizer(),path,base,
                                       now,after,3,200,120,6,cover)
        soldier.cache.BuildPathToTile.assert_not_called()
        return self.choose(soldier,path,score,best),score,detail,left

    def test_second_caster_and_two_existing_routes(self):
        """The observed first caster is absent. Either safe separation can beat a weak action."""
        self.assertEqual([(1,41)],self.timeline.visibility_reads)
        self.assertEqual([21],[r.ObjectID for r in self.fx.refs])
        self.assertEqual((True,4,0,41),self.memory.ReadExposure(self.one,self.end))
        self.assertEqual((True,4,0,41),self.memory.ReadExposure(self.two,self.second_end))
        for second in (False,True):
            won,score,detail,remaining=self.rank(second)
            self.assertTrue(won)
            self.assertLessEqual(score,72)
            self.assertEqual(46,remaining)
            self.assertIn("repeat_impact=41 shared_before=4.0 shared_after=0.0 repeat_reason=separate",detail)
            self.assertFalse(self.rank(second,best=100.8933)[0])
            self.assertFalse(self.rank(second,best=118.6667)[0])

    def test_full_formation_changes_both_initial_pair_predictions(self):
        """The observed six positions allow a new partner at either D52 endpoint."""
        for identity,x,y in ((13,6,47),(14,7,50),(15,16,44),(16,15,56)):
            ally=self.fx.native.soldier(identity,Tile(x,y,1))
            ally.UnitSize=1
        self.prepare()
        for second in (False,True):
            won,score,evidence,_=self.rank(second)
            self.assertEqual((False,30),(won,score))
            self.assertIn("shared_before=4.0 shared_after=4.0 repeat_reason=still_shared",evidence)
        # Second observed position before its move. Do not feed the later attack position back.
        self.fx.caster.TileLocation=Tile(28,51,1)
        self.prepare()
        self.assertEqual((True,0.0,4.0,41),self.memory.ReadExposure(self.one,self.end))
        self.assertEqual((True,0.0,0.0,41),self.memory.ReadExposure(self.two,self.second_end))

    def test_real_ap_loss_can_reverse_weak_action_comparison(self):
        """A renamed two-point shot and a one-point fallback keep their native AP restrictions."""
        import test_poison_exit_comparison as offers
        fixture=offers.PoisonExitTests()
        fixture.setUp()
        before=list(fixture.own.ActionPoints)
        now,after=fixture.env["GetMoveAttackOptions"](fixture.own,self.fx.refs)[:2]
        self.assertEqual((45,21),(now,after))
        self.assertEqual(before,fixture.own.ActionPoints)
        self.assertTrue(self.rank(best=45,now=45,after=45)[0])
        won,score,detail,_=self.rank(best=45,now=now,after=after)
        self.assertFalse(won)
        self.assertEqual(30,score)
        self.assertIn("lost_attack_ap=24",detail)

    def test_no_reward_for_transfer_or_duplicate_exposure(self):
        """Retaining risk alongside a different ally and duplicated identical offers earn nothing."""
        ally=self.fx.native.soldier(13,Tile(18,48,1))
        ally.UnitSize=1
        self.fx.refs.AddItem(ref(21))
        self.prepare()
        self.assertEqual((True,4,4,41),self.memory.ReadExposure(self.one,self.end))
        self.assertEqual((False,30),self.rank()[:2])
        self.assertIn("repeat_reason=still_shared",self.rank()[2])
        self.assertFalse(self.memory.ReadExposure(ally,self.end)[0])
        self.two.TileLocation=Tile(30,50,1)
        self.prepare()
        self.assertIn("repeat_reason=no_shared_origin",self.rank()[2])

    def test_invalid_or_unseen_caster_and_replaced_frame(self):
        """Never borrow equipment from a former ally, an unseen caster or a stale world."""
        self.fx.caster.controlled=True
        self.prepare()
        self.assertEqual((False,30,"",48),self.rank())
        self.fx.caster.controlled=False
        self.fx.caster.TileLocation=Tile(80,80,1)
        self.prepare()
        self.assertIn("no_shared_origin",self.rank()[2])
        self.fx.refs.clear()
        self.prepare()
        self.assertEqual((False,30,"",48),self.rank())
        self.fx.refs.AddItem(ref(21))
        self.fx.caster.TileLocation=Tile(19,54,1)
        self.prepare()
        self.timeline.put(42,native.NativeContext("other"),[])
        self.assertEqual((False,30,"",48),self.rank())

    def test_intermediate_checks_budget_and_activation(self):
        """A failed extra check preserves the original movement score and cannot create an order."""
        self.fx.native.hazards.append(self.middle)
        self.assertIn("repeat_reason=tile_hazard",self.rank()[2])
        self.assertEqual((False,30),self.rank()[:2])
        self.fx.native.hazards.clear()
        self.assertIn("repeat_reason=cover_budget",self.rank(cover=1)[2])
        self.delayed.ReadDelayedRisk=lambda t:(0,0,0,0) if t==self.middle else (0,0,0,1)
        self.assertIn("delayed_risk_or_unknown",self.rank()[2])
        self.delayed.ReadDelayedRisk=lambda t:(5,5,1,1) if t==self.middle else (0,0,0,1)
        self.assertFalse(self.rank()[0])
        self.delayed.ReadDelayedRisk=lambda _:(0,0,0,1)
        self.one.cache.GetPathCostToTile=lambda _:9
        self.assertIn("repeat_reason=path_cost",self.rank()[2])
        self.assertEqual((False,2),self.rank(base=2)[0:2])

    def test_independent_valuation_no_stacking(self):
        """Cap the credited relief, preserve a stronger plan and charge AP, travel and risk."""
        score=self.env["RepeatGrenadeScore"]
        value=score(30,4,0,10,0,4,0)
        self.assertAlmostEqual(49.5,value)
        self.assertEqual(52,score(52,4,0,10,0,4,0))
        self.assertEqual(72,score(20,40,0,1,0,1,0))
        self.assertAlmostEqual(value-5,score(30,4,0,10,5,4,0))
        self.assertLess(score(30,4,0,10,0,5,1),value)
        for args in ((4,1,10,0,4,0),(0,0,10,0,4,0),(4,-1,10,0,4,0),(4,0,10,0,4,9)):
            self.assertEqual(30,score(30,*args))

    def test_source_connects_only_combat_scoring_to_current_dispatch(self):
        """The recorder does not create the observation or dispatch an extra action."""
        choice=function_body(PLANNER,"ChooseMove")
        decision=decision_flow(CONTROLLER)
        self.assertLess(decision.index("RepeatRisk.Refresh("),decision.index("RepeatRisk.Prepare("))
        move_call = decision.index("class'APX_MissionPlanner'.static.ChooseMove(")
        self.assertLess(decision.index("RepeatRisk.Prepare("), move_call)
        self.assertIn("FailedSweepReason, RepeatRisk,", decision[move_call:decision.index(";", move_call)])
        self.assertLess(choice.index("GetMoveAttackOptions("),choice.index("CompareRepeatGrenadeMove("))
        self.assertIn("bCombatGoal && PairRisk != none && iEmergencyRoute == 0 && !bCoverUrgent",choice)
        self.assertIn('QueueRoutineOverwatchMarker("repeat_grenade"',decision)
        self.assertLess(decision.index("!RepeatRisk.IsCurrent()"),decision.index("PrepareChosenMove("))
        for method in ("CheckRepeatRoute","CompareRepeatGrenadeMove"):
            self.assertNotRegex(function_body(PLANNER,method),r"BuildPathToTile|GetAllPathableTiles|SubmitGameState")
        self.assertNotRegex(SOURCE,r"GetAmmo|GetCooldown|GetCharges|\.ActionPoints|SubmitGameState")


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class ThrowContractTests(unittest.TestCase):
    """Check the stock family used in the Trainyard evidence."""

    def test_stock_thrown_item_and_effect_lookup(self):
        """Validate declaration, separate direct-effect list and weapon-based radius."""
        sdk=Path(os.environ["APX_SDK_SOURCE_ROOT"])/"XComGame"/"Classes"
        item=function_body((sdk/"X2Item_DefaultGrenades.uc").read_text(encoding="cp1252"),"CreateMutonGrenade")
        self.assertRegex(item,r"Template.iRadius\s*=\s*4;")
        self.assertIn("Template.ThrownGrenadeEffects.AddItem(WeaponDamageEffect)",item)
        ability=function_body((sdk/"X2Ability_Grenades.uc").read_text(encoding="cp1252"),"ThrowGrenade")
        self.assertIn("RadiusMultiTarget.bUseWeaponRadius = true",ability)
        self.assertIn("MultiTargetLookupType = TELT_ThrownGrenadeEffects",
                      (sdk/"X2Ability.uc").read_text(encoding="cp1252"))
