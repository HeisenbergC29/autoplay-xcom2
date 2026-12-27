"""#520. Exercise actual two-shot UC policies and the controller's single-order boundary."""
from collections import Counter
from copy import copy
from itertools import product
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_cone_retreat as retreat
import test_single_shot_outcomes as single
import test_shield_miss_damage as split
import test_target_alternative_v95 as evidence
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, CHECKS, function_body

ref, tile = retreat.ref, retreat.tile
VOLLEY = CHECKS.without_comments((CLASSES/"APX_ConeVolley.uc").read_text())
SUPPORT = CHECKS.without_comments((CLASSES/"APX_ConeSupport.uc").read_text())


def methods(source):
    """Adapt UC locals, value copies and reference parameters, keeping the decision code intact."""
    names = re.findall(r"^var (?:private(?:write)? )?\S+ (.*?);",source,re.M)
    fields = ",".join(names).replace(" ","").replace("Lines","Detail")
    code = {}
    for name,args in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\(([^)]*)\)", source, re.S):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg.strip())
        body = function_body(source,name)
        body = body.replace("new(self) class'APX_ConeVolley'", "NewVolley()")
        body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.",body)
        body = body.replace("for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)",
                            "for Index in range(Action.AvailableTargets.Length)")
        body = body.replace("local Impact Roll;", "Roll=NS(Share=0,bMiss=false,bOrdinary=false,bBypass=false);")
        body = body.replace("local APX_ConeVolley Row, Same, Other;", "Same=none; Other=none;")
        body = body.replace("local Exposure Total;", "Total=Exposure();")
        body = body.replace("local Exposure Best, Split;", "Best=Exposure();")
        body = body.replace("local float Protection;", "Protection=0;")
        body = body.replace("local float Block;", "Block=0;")
        body = body.replace("local int IfAlive, IfDead;", "IfDead=0;")
        body = body.replace("local bool bTimingOnly;", "bTimingOnly=false;")
        body = body.replace("local float Weight, Sum;", "Sum=0;")
        body = re.sub(r"ApplyRoll\(Roll, (\w+), (\w+)\);", r"\1,\2=ApplyRoll(Roll,\1,\2);",body)
        if name == "ApplyRoll":
            body += "return HP,Protection;"
        if source is SUPPORT:
            body = re.sub(r"\bLines\b","Detail",body)
        body = body.replace("local int PartnerID;", "PartnerID=0;")
        code[name] = compile_fragment(name,params,"global "+fields+";"+body,{}).__code__
    return fields.split(","),code


def bind(compiled, **args):
    """Allocate separate zeroed UC object state for every retained row and each decision."""
    fields, code = compiled
    obj = NS(**dict.fromkeys(fields,0))
    env = vars(obj)
    env.update(NS=NS, UCArray=UCArray, INDEX_NONE=-1, eStat_HP="eStat_HP",Abs=abs, FMin=min, FMax=max, string=str,
               XComGameState_Ability=lambda x:x, XComGameState_Unit=lambda x:x, **args)
    for name,method in code.items():
        env[name] = FunctionType(method,env)
    return obj


def exposure():
    """Initialize an empty opening or conditional reply by value."""
    return NS(Shot=None,Partner=None,Fatal=0.,Loss=0.,Net=0.)


def new_volley(reader, code):
    """Use the verified post-shield reader, regeneration and native miss threshold."""
    return bind(code,Outcomes=UCArray(),Exposure=exposure, APX_RegenerationChoice=reader,
                APX_BindMiss=NS(PostShieldDamage=retreat.terrain.cones.ConeTests.damage),
                X2AbilityToHitCalc_StandardAim=NS(ReasonableShotMinimumToEnableAimAssist=50))


def fresh_shots(offers):
    """Rebind the shared translated weapon code to a separate store for each action."""
    store = NS(Offers=UCArray(), Plans=UCArray())
    env = dict(vars(offers),Store=store, UCArray=UCArray,string=str)
    for key,fn in vars(offers).items():
        if isinstance(fn,FunctionType) and "Store" in fn.__globals__:
            env[key] = FunctionType(fn.__code__,env,argdefs=fn.__defaults__)
    for key in ("BeginStandard","PriceStandard","StandardBindMiss","StandardBindValue","ExportConeShot"):
        setattr(store,key,env[key])
    return store


def reference_rolls(case,chance):
    """Count all SDK aim, spread and bonus dice independently of the production weighting."""
    part = case["Part"]
    aim = single.aim_counts(case["Breakdown"],chance)
    counts = Counter(part.Damage+i+int(j<part.PlusOne)
                     for i in range(-part.Spread,part.Spread+1) for j in range(100))
    denominator = 100*sum(counts.values())
    for base,count in counts.items():
        for index,raw in enumerate((base,base+part.Crit,int(base*case["GrazeMultiplier"]))):
            if aim[index]:
                yield raw,case["Armor"],part.Pierce,False,False,aim[index]*count/denominator
    if aim[3]:
        yield (case["MissDamage"],0 if case["bIgnoreMissArmor"] else case["Armor"],case["MissPierce"],
               case["bBypassMissShields"],True,aim[3]/100)


def remaining(roll,hp,shield):
    """Apply the independent SDK shield and mitigation algorithm to a single impact."""
    raw,armor,pierce,bypass,_,_ = roll
    _,lost,spent = split.take_damage(raw,armor,pierce,0 if bypass else shield,hp)
    return hp-lost,shield-spent


def reference_pair(case,heal,after_hit,after_miss):
    """Stop when dead. Charge the extra recovery once, after the final live shot."""
    hp,shield = case["Health"],case["Shield"]
    fatal = net = 0.
    for opening in reference_rolls(case,case["EffectiveChance"]):
        left,guard = remaining(opening,hp,shield)
        if not left:
            net += opening[-1]*(hp+shield-guard)
            continue
        chance = after_hit
        if opening[-2]:
            chance = after_miss if case["RawChance"]>=50 else case["EffectiveChance"]
        for reply in reference_rolls(case,chance):
            end,protection = remaining(reply,left,guard)
            recovery = min(heal,10-end)-min(heal,10-hp) if end else 0
            weight = opening[-1]*reply[-1]
            fatal += weight*int(end>0)
            net += weight*(hp-end+shield-protection-recovery)
    return fatal,4+fatal,net


class SupportTests(unittest.TestCase):
    """Reuse the D15 actors, histories, caches and dispatch fixture without recollecting its cases."""

    @classmethod
    def setUpClass(cls):
        """Share the two policy translations and the per-soldier capture fragment."""
        retreat.RetreatTests.setUpClass()
        cls.volley = methods(VOLLEY)
        cls.support = methods(SUPPORT)
        main = retreat.orders.MAIN
        start = main.index("if (ConeTeam != none)\n                ConeTeam.Capture")
        body = main[start:main.index("if (FireOrder != none)",start)]
        cls.capture = staticmethod(compile_fragment("CaptureActor",
            "self,ConeTeam,TargetReview,UnitState,Candidate,TargetIndex,DelayedThreatEnemies",body,{}))

    def setUp(self):
        """D15 sniper and specialist. Start without a verified way out."""
        self.f = f = retreat.RetreatTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.c, self.d = c,d = f.c,f.d
        self.sniper = c.victim
        f.routes.Routes.clear()
        f.driver.HasAmbushStationaryHazard = Mock(return_value=False)
        self.partner = actor = c.objects[63468]
        second = self.rifle = d.s.second
        self.cache = d.s.caches[2]
        self.action = self.cache.AvailableActions[0]
        self.cache.UnitObjectRef = second.OwnerStateObject = second.GetSourceWeapon().OwnerStateObject = ref(63468)
        for key in ("Abilities","ActionPoints","InventoryItems","IsAbleToAct","HasSoldierAbility",
                    "IsUnitAffectedByEffectName","GetCurrentStat"):
            setattr(actor,key,getattr(d.scene.b,key))
        vars(actor).update(TileLocation=tile(20,14,1), GetReference=lambda:ref(63468),ReserveActionPoints=UCArray())
        d.s.caches[63468] = self.cache
        c.objects.update({12:second,32:second.GetSourceWeapon()})
        self.action.AvailableTargets[0].PrimaryTarget = ref(63506)
        second.tables[63506] = retreat.direct.regen.shot_table(78)
        self.review = evidence.bind_review(d.fx, NS())
        self.original_bind = f.bind
        f.bind = self.price_reader
        f.review = self.price_reader()
        self.team = self.new_team()

    def price_reader(self):
        """Preserve the original per-slot count while qualifying the partner against the same history."""
        review = self.original_bind()
        review.NewShotOffers = lambda:fresh_shots(self.d.live)
        return review

    def new_team(self):
        """Retain the actual actor and slot checks, with no pending second order."""
        return bind(self.support, Rows=UCArray(),Actors=UCArray(),Original=None,Selected=None,Detail="",
                    Baseline=exposure(),Best=exposure(),PartnerFirst=exposure(),XCOMHISTORY=self.c.history,
                    APX_LastSoldier=self.f.last, APX_MissionPlanner=self.f.plan,
                    APX_ConeVolley=NS(Better=new_volley(self.d.reader,self.volley).Better),
                    NewVolley=lambda:new_volley(self.d.reader,self.volley))

    def offer(self,actor,action,score):
        """Populate the actual per-slot chooser ledger before calling the controller's capture."""
        for index,link in enumerate(action.AvailableTargets):
            self.review.NoteAttackScore(action.AbilityObjectRef.ObjectID,index,link,score-index,False,"attack_gate")
        self.capture(self.f.driver,self.team,self.review,actor,action,0,self.c.f.visible)

    def choose(self, *, reverse=False, **flags):
        """Forward the two real candidate calls, winning sniper offer, gate and native dispatch."""
        actors = [(self.sniper,self.d.action,45.84),(self.partner,self.action,31.64)]
        for inputs in (reversed(actors) if reverse else actors):
            self.offer(*inputs)
        return self.f.choose(ConeTeam=self.team,TargetReview=self.review,**flags)

    def overlap(self):
        """Control case. One extra legal sniper slot allows a reply against the specialist's target."""
        self.d.action.AvailableTargets.append(NS(PrimaryTarget=ref(63506),AdditionalTargets=UCArray()))
        self.d.ability.tables[63506] = retreat.direct.regen.shot_table(61)

    def test_separate_targets(self):
        """D15-like split lines cannot be conflated into a common target or paired elimination."""
        self.choose()
        self.assertEqual("keep",self.team.Gate)
        self.assertEqual((1,1),(round(self.team.Baseline.Fatal), round(self.team.PartnerFirst.Fatal)))
        self.f.cast.assert_called_once_with(self.d.action,0,[])
        self.f.move.assert_not_called()
        self.assertEqual((1,1),(self.d.ability.GetShotBreakdown.call_count,self.rifle.GetShotBreakdown.call_count))
        self.assertIn("63468.12.32.63506.78",self.f.marker.call_args.args[1])
        self.assertNotIn(".63507.74",self.f.marker.call_args.args[1])

    def flexible(self):
        """Synthetic alternative. The specialist has only X, the sniper has X and a 25% finish on Y."""
        self.overlap()
        self.c.a.stats["eStat_HP"] = 4
        self.d.ability.tables[63506] = retreat.direct.regen.shot_table(25)
        self.action.AvailableTargets[0].PrimaryTarget = ref(63507)
        self.rifle.tables[63507] = retreat.direct.regen.shot_table(78)

    def test_change_opening(self):
        """With one possible 5-damage opening, the adaptive reply beats either fixed sniper target."""
        self.flexible()
        row = self.choose()
        self.assertEqual("support",self.team.Gate,self.f.marker.call_args)
        self.assertIs(row.BestUnit,self.partner)
        self.assertEqual((12,0,63507),(self.review.SelectedAbility,self.review.SelectedSlot,self.review.SelectedTarget))
        self.f.cast.assert_called_once_with(self.action,0,[])
        self.f.move.assert_not_called()
        self.assertAlmostEqual(0.61*0.78/3,1-self.team.Baseline.Fatal)
        # 5 HP left only on a five-point opening. With less damage, take the confirmed alternative.
        self.assertAlmostEqual(0.26*(0.61*2/3)+0.74*0.25,1-self.team.Best.Fatal)
        self.assertAlmostEqual(4+self.team.Best.Fatal,self.team.Best.Loss)
        self.assertEqual(2,self.d.ability.GetShotBreakdown.call_count)
        self.rifle.GetShotBreakdown.assert_called_once()
        self.assertEqual(10,self.c.b.stats["eStat_HP"])
        self.assertEqual(["standard","standard"],self.partner.ActionPoints)

    def after_specialist(self, remaining):
        """Advance the actual history and replace all per-decision readers. Only observed HP is supplied."""
        self.flexible()
        self.choose(reverse=True)
        self.f.cast.assert_called_once_with(self.action,0,[])
        c,d,f = self.c,self.d,self.f
        self.partner.ActionPoints.clear()
        c.b.stats["eStat_HP"] = remaining
        c.frame = Mock(HistoryIndex=8)
        c.history.GetCurrentHistoryIndex = lambda:8
        c.history.GetGameStateFromHistory = lambda i:c.frame if i==8 else None
        vars(d.scene.world.history).update(vars(c.history))
        d.cache.LastUpdateHistoryIndex = 8
        d.s.player.MissStreak = int(remaining==10)
        f.f.snapshot = retreat.terrain.new_snapshot()
        f.bind_frame()
        f.driver.HasAmbushStationaryHazard = Mock(return_value=False)
        f.review = self.price_reader()
        self.review = evidence.bind_review(d.fx, NS())
        self.team = self.new_team()
        f.marker.reset_mock()
        result = self.choose(FocusHistoryIndex=8)
        self.assertEqual(2,f.cast.call_count)
        self.assertEqual(1,self.rifle.GetShotBreakdown.call_count)
        f.move.assert_not_called()
        return result

    def test_confirmed_hit(self):
        """A committed five-point hit makes the shared target a viable finish on the new frame."""
        row = self.after_specialist(5)
        self.assertEqual("shot_may_save",self.f.review.Reason)
        self.assertEqual(0,row.BestTargetIndex)
        self.assertAlmostEqual(0.61*2/3,self.f.review.ShotKill)
        self.f.cast.assert_called_with(self.d.action,0,[])

    def test_confirmed_miss(self):
        """After a miss read the new streak and pick the other target. No partner action remains."""
        row = self.after_specialist(10)
        self.assertEqual("fresh_target",self.team.Gate,self.f.marker.call_args)
        self.assertEqual(1,row.BestTargetIndex)
        self.assertEqual(76,self.team.Original.Chance)
        self.f.cast.assert_called_with(self.d.action,1,[])
        self.assertIn("partner_first=-",self.f.marker.call_args.args[1])
        self.assertIn("history=8",self.f.marker.call_args.args[1])

    def test_priority_and_single_source(self):
        """A qualifying partner cannot pay for ignoring the earlier mission guards."""
        self.flexible()
        self.choose(bSquadUrgentHealAvailable=True)
        self.assertEqual("controller",self.f.review.Reason)
        self.rifle.GetShotBreakdown.assert_not_called()
        self.f.cast.assert_called_once_with(self.d.action,0,[])

    def test_no_offer_is_not_zero_risk(self):
        """Reserve AP disqualify an ally. No numerical comparison exists without a second link."""
        self.partner.ReserveActionPoints.append("overwatch")
        self.choose()
        self.assertEqual("no_partner",self.team.Gate)
        self.assertIn("baseline=- partner_first=- best=-",self.f.marker.call_args.args[1])
        self.assertIsNone(self.team.Selected)
        self.rifle.GetShotBreakdown.assert_not_called()

    def test_keep_retreat(self):
        """Preserve #518's verified two-AP retreat instead of spending the sniper's movement budget."""
        self.flexible()
        self.f.routes = retreat.retained(self.f.path)
        self.choose()
        self.f.move.assert_called_once_with(self.f.pawn,self.f.path)
        self.f.cast.assert_not_called()
        self.rifle.GetShotBreakdown.assert_not_called()
        self.assertEqual("retreat",self.f.review.Reason)
        self.assertFalse(self.f.review.bSupportWindow)

    def test_still_exposed(self):
        """An unhelpful route on the roof does not block the qualified support pair."""
        self.flexible()
        self.f.path[:] = [self.f.path[0]] + [tile(x,14,5) for x in range(27,32)]
        self.f.routes = retreat.retained(self.f.path)
        self.choose(MissionRecorder=None)
        self.assertEqual(2,self.f.review.Away.Approaching)
        self.assertEqual("support",self.team.Gate)
        self.f.cast.assert_called_once_with(self.action,0,[])
        self.f.marker.assert_not_called()

    def test_safe_shot(self):
        """A shot already capable of preventing the lethal pair remains protected."""
        self.flexible()
        self.c.b.stats["eStat_HP"] = 4
        self.choose()
        self.assertEqual("shot_may_save",self.f.review.Reason)
        self.f.cast.assert_called_once_with(self.d.action,0,[])
        self.rifle.GetShotBreakdown.assert_not_called()

    def test_incomplete_weapon(self):
        """Dropping an unqualified slot cannot manufacture a qualified one-target partner."""
        self.action.AvailableTargets.append(NS(PrimaryTarget=ref(63507),AdditionalTargets=UCArray()))
        self.offer(self.partner,self.action,3)
        self.assertEqual(([],[]),(self.team.Actors,self.team.Rows))
        self.assertFalse(self.team.bIncomplete)
        self.action.AvailableTargets[1].PrimaryTarget = ref(63506)
        self.offer(self.partner,self.action,40)
        self.assertTrue(self.team.bIncomplete)

    def test_scan_bounds(self):
        """Reject a fifth actor or duplicate without ever retaining a partial row."""
        self.team.Actors.extend([NS(ObjectID=i) for i in range(4)])
        self.offer(self.partner,self.action,20)
        self.assertTrue(self.team.bIncomplete)
        self.assertFalse(self.team.Rows)
        self.assertEqual(4,len(self.team.Actors))

    def test_third_actor(self):
        """A third legal rifle gets its own order, without joining two unrelated partners."""
        self.flexible()
        soldier = self.c.objects[63474]
        vars(soldier).update(vars(self.partner),ObjectID=63474,GetReference=lambda:ref(63474),
                             Abilities=UCArray([ref(13)]),InventoryItems=UCArray([ref(33)]))
        item = copy(self.rifle.GetSourceWeapon())
        item.ObjectID, item.OwnerStateObject = 33,ref(63474)
        gun = copy(self.rifle)
        vars(gun).update(ObjectID=13,OwnerStateObject=ref(63474),SourceWeapon=ref(33),
                         GetSourceWeapon=lambda:item, GetShotBreakdown=Mock(return_value=(49,retreat.direct.regen.shot_table(49))))
        action,cache = copy(self.action),copy(self.cache)
        action.AbilityObjectRef = ref(13)
        cache.AvailableActions,cache.UnitObjectRef = UCArray([action]),ref(63474)
        self.d.s.caches[63474] = cache
        self.c.objects.update({13:gun,33:item})
        self.offer(soldier,action,30)
        self.choose()
        self.assertEqual("support",self.team.Gate)
        self.assertEqual(3,len(self.team.Actors))
        gun.GetShotBreakdown.assert_called_once()
        self.assertIs(self.sniper,self.team.Best.Partner)
        self.f.cast.assert_called_once_with(self.action,0,[])

    def test_changed_weapon(self):
        """The observed cache cannot lend a partner a weapon from another actor."""
        self.flexible()
        self.rifle.GetSourceWeapon().OwnerStateObject = ref(63480)
        self.choose()
        self.assertEqual("unpriced",self.team.Gate)
        self.f.cast.assert_called_once_with(self.d.action,0,[])
        self.assertIsNone(self.team.Selected)

    def test_target_condition(self):
        """A native target veto before pricing leaves the original shot untouched."""
        self.flexible()
        self.rifle.GetMyTemplate().CheckTargetConditions.return_value = "AA_NotVisible"
        self.choose(reverse=True)
        self.assertEqual("unavailable",self.team.Gate)
        self.f.cast.assert_called_once_with(self.d.action,0,[])
        self.rifle.GetShotBreakdown.assert_not_called()

    def invalidate(self,change):
        """Expire either side at the independent recheck after selecting a better opener."""
        self.flexible()

        def during_marker(kind,_):
            """Change a native observation only after the support comparison completed."""
            if kind=="cone_support":
                change()

        self.f.marker.side_effect = during_marker
        row = self.choose()
        self.assertEqual("support",self.team.Gate)
        self.assertIs(self.c.frame,row.RejectedContactFrame)
        self.f.cast.assert_not_called()
        self.f.move.assert_not_called()

    def test_lost_reply(self):
        """If the sniper can no longer act, invalidate a previously justified specialist opening."""
        self.invalidate(lambda:setattr(self.sniper,"IsAbleToAct",lambda:False))

    def test_lost_owner(self):
        """A reassigned specialist source cannot be sent even when the selected target remains visible."""
        self.invalidate(lambda:setattr(self.rifle,"OwnerStateObject",ref(63480)))

    def test_weapon_transferred(self):
        """A last-moment change of item owner cancels an otherwise current ability."""
        self.invalidate(lambda:setattr(self.c.objects[32],"OwnerStateObject",ref(63480)))

    def test_weapon_removed(self):
        """A missing weapon in the reply inventory invalidates the opening too."""
        self.invalidate(self.sniper.InventoryItems.clear)

    def test_ability_mismatch(self):
        """Reject a history entry whose ID disagrees with the actor's cached action."""
        self.rifle.ObjectID = 13
        self.offer(self.partner,self.action,40)
        self.assertFalse(self.team.Rows)

    def test_lost_target(self):
        """A changed cache target at the same slot cancels the comparison and dispatch."""
        def replace_slot():
            """Present a new immutable action with the same ability and a different target."""
            replacement = copy(self.action)
            replacement.AvailableTargets = UCArray([NS(PrimaryTarget=ref(63506),AdditionalTargets=UCArray())])
            self.cache.AvailableActions[0] = replacement
        self.invalidate(replace_slot)

    def test_map_changes(self):
        """A rebuilt map cancels the entire decision even on an unchanged history index."""
        self.flexible()
        original = self.rifle.GetShotBreakdown.side_effect

        def rebuild(target):
            """Replace the navigation state while reading the specialist's table."""
            self.f.f.world.NumRebuilds += 1
            return original(target)

        self.rifle.GetShotBreakdown.side_effect = rebuild
        self.choose()
        self.f.cast.assert_not_called()
        self.f.move.assert_not_called()

    def test_damage_only_tie(self):
        """Reversing the actor iteration cannot force another opening for a damage-only advantage."""
        self.choose(reverse=True)
        self.assertEqual("keep",self.team.Gate)
        self.assertIsNone(self.team.Selected)
        self.assertIs(self.partner,self.team.PartnerFirst.Shot.Actor)
        self.f.cast.assert_called_once_with(self.d.action,0,[])

    def install_tick(self):
        """Bind the same Faceless as owner and recipient of its current tick."""
        active,tick = self.d.scene.install_regeneration(10)
        active.ApplyEffectParameters.TargetStateObjectRef = ref(63507)
        active.ApplyEffectParameters.SourceStateObjectRef = ref(63507)
        self.c.b.GetAssociatedPlayerID = lambda:8
        self.c.objects[55] = active
        self.c.b.AffectedByEffects.append(ref(55))
        return active.GetX2Effect(),tick

    def test_d17_turn_begin_only(self):
        """Preserve regeneration at the next enemy turn. Neither preview executes the effect."""
        _,tick = self.install_tick()
        self.flexible()
        self.choose()
        self.assertEqual("support",self.team.Gate,self.f.marker.call_args)
        self.assertEqual(2,self.team.Original.Heal)
        self.assertAlmostEqual(0.61*0.78/3,1-self.team.Baseline.Fatal)
        tick.assert_not_called()

    def test_d17_unresolved_binding(self):
        """Q1780's mismatch leaves pre-turn eliminations knowable. Discard all post-turn damage."""
        effect,tick = self.install_tick()
        effect.EffectTickedFn = Mock(side_effect=AssertionError("unexpected tick"))
        self.flexible()
        self.choose()
        self.assertEqual("support",self.team.Gate)
        self.assertTrue(all(r.bUnknownNet for r in self.team.Rows))
        self.assertEqual((-1,-1),(self.team.Baseline.Net,self.team.Best.Net))
        self.assertAlmostEqual(0.61*0.78/3,1-self.team.Baseline.Fatal)
        self.assertEqual("custom_tick",self.d.reader.ReadTick(self.c.history,self.c.b,0,"")[0])
        tick.assert_not_called()
        effect.EffectTickedFn.assert_not_called()

    def test_unverified_timing(self):
        """A possible tick between shots invalidates the pair, even with a known heal amount."""
        effect,tick = self.install_tick()
        effect.bCanTickEveryAction = True
        self.flexible()
        self.choose()
        self.assertEqual("unpriced",self.team.Gate)
        self.assertIsNone(self.team.Selected)
        self.f.cast.assert_called_once_with(self.d.action,0,[])
        tick.assert_not_called()

    def test_relevant(self):
        """Avoid collecting extra offers outside the distinct two-melee scope."""
        self.assertTrue(self.team.Relevant(self.c.f.visible))
        self.assertFalse(self.team.Relevant(UCArray([ref(63506)]*2)))
        self.assertFalse(self.team.Relevant(UCArray([ref(63506),ref(63507),ref(63509)])))
        self.c.a.IsMeleeOnly = lambda:False
        self.assertFalse(self.team.Relevant(self.c.f.visible))

    def volley_for(self,case,actor,heal):
        """Use the actual roll export with a four-HP ordinary reply from the other enemy."""
        volley = new_volley(self.d.reader,self.volley)
        raw = case["RawChance"]
        vars(volley).update(Actor=actor, Enemy=63507, Raw=raw, Chance=case["EffectiveChance"],
                            AfterHit=raw, AfterMiss=min(100,raw+30), Health=case["Health"], Maximum=10,
                            Armor=case["Armor"], Shield=case["Shield"], HitPierce=case["Part"].Pierce,
                            Heal=heal, Remaining=4)
        self.assertTrue(self.d.reader.ExportConeRolls(volley,case["Breakdown"],case["Part"],case["GrazeMultiplier"]))
        volley.AddMiss(case["MissDamage"],case["MissPierce"],case["bIgnoreMissArmor"],case["bBypassMissShields"])
        return volley

    def check_pair(self,case,heal):
        """Verify every metric including residual shield, wound recovery and miss assistance."""
        first,second = (self.volley_for(case,actor,heal) for actor in (63468,63480))
        expected = reference_pair(case,heal,second.AfterHit,second.AfterMiss)
        self.assertTrue(first.Evaluate(5,second,None))
        for forecast,observed in zip(expected,(first.Fatal,first.Loss,first.Net)):
            self.assertAlmostEqual(forecast,observed)

    def test_rolls_with_defenses(self):
        """Cover signed shares and both sides of the assistance threshold with distinct defenses."""
        for raw,(hp,armor,shield,ignore,bypass) in product((49,50,61),
                [(10,0,0,False,False),(7,3,2,True,False),(4,5,4,False,True),(2,3,6,True,True)]):
            with self.subTest(raw=raw,hp=hp):
                case = split.protected(raw,crit=50 if raw==61 else 17,graze=20,assisted=raw+15,
                                       damage=5,spread=1,plus=25,bonus=2,pierce=1,hp=hp,armor=armor,shield=shield,
                                       miss=2,stock_pierce=1,ignore=ignore,bypass=bypass)
                self.check_pair(case,2)

    def test_second_elimination(self):
        """A split can remove both sources. A repeated actor or wrong target cannot count twice."""
        case = split.protected(100,graze=0,hp=1)
        first,second = (self.volley_for(case,actor,2) for actor in (63468,63480))
        self.assertFalse(first.Evaluate(5,first,None))
        self.assertFalse(first.Evaluate(5,None,second))
        second.Enemy = 63506
        self.assertFalse(first.Evaluate(5,second,None))
        self.assertTrue(first.Evaluate(5,None,second))
        self.assertEqual((0,0,2),(first.Fatal,first.Loss,first.Net))

    def test_report_and_history(self):
        """The real frozen comparison must link to the specialist without fabricating a result."""
        self.flexible()
        self.choose()
        record,log = retreat.direct.record,retreat.direct.LOG
        details = self.f.marker.call_args.args[1]
        chosen = "kind=action|unit=63468|ability=StandardShot|ability_id=12|target=63507|accepted=true"
        lines = [record(1,"start","revision=mission-report-v146"),record(2,"decision","history=7|turn=3"),
                 record(3,"chosen",chosen),record(4,"marker","kind=cone_support|details="+details)]
        raw = "\n".join(lines)
        for label,sample in (("current",raw),("stale",raw.replace("history=7 reason","history=6 reason")),
                             ("old",raw.replace("v146","v145")),("other",raw.replace("unit=63468","unit=63480",1)),
                             ("bad_link",raw.replace(".63507.78",".63507.101")),("duplicate",raw+"\n"+lines[3].replace("seq=4","seq=5")),
                             ("ambiguous",raw+" subject=63480"),("missing",raw.replace("best=","lost="))):
            with self.subTest(case=label):
                data = log.analyze_logs([("Launch.log",sample)])
                row = data["sessions"][0]["decision_evidence"]["decisions"][0]
                self.assertEqual(label=="current","cone_support" in row)
                if label=="current":
                    review = row["cone_support"]
                    self.assertEqual((63480,63468,3),(review["subject"],review["best"]["unit"],len(review["offers"])))
                    self.assertIn("support forecast support",log.human_summary(data))
                    self.assertNotEqual("matched_result",row["status"])


class SupportReportTests(unittest.TestCase):
    """Keep corrupted or partial markers out of v146 decision evidence."""

    def test_links_and_policies(self):
        """Refuse duplicated slots, mixed sources, unknown actors and non-finite forecasts."""
        api = retreat.direct.LOG.EVIDENCE
        base = "/1.11.31.41.61/2.12.32.42.78"
        offers = api.support_offers(base)
        for suffix in ("/1.11.31.41.50","/1.11.31.43.30","/1.11.32.42.50","/3.13.33.41.110",
                       "/3.13.33.41.60/4.14.34.42.70/5.15.35.41.30"):
            self.assertIsNone(api.support_offers(base+suffix))
        for policy in ("1/41/0/1/5/1","1/41/1/0/4/2","1/41/3/0/4/2","1/42/2/0/4/2",
                       "1/41/2/nan/4/1","1/41/2/0/inf/1","1/41/2/0/4/-3","1/41/2/x/4/1"):
            self.assertIsNone(api.support_policy(policy,offers))
        self.assertIsNone(api.support_policy("1/41/2/0/4/-1",offers)["net_damage"])

    def test_single_actor_and_missing_partner(self):
        """Separate an unpriced refusal from an observed change of target with a spent partner."""
        choice = dict(kind="action",ability="SniperStandardFire",unit=1,ability_id=11,target=42)
        fields = "history=8 unit=1 ability_id=11 target=42 subject=1 route=no_offer reason="
        marker = dict(seq=7,details=fields+"no_partner baseline=- partner_first=- best=-")
        read = retreat.direct.LOG.EVIDENCE.support_comparison
        self.assertNotIn("baseline",read([marker],choice,8))
        marker["details"] = (fields+"fresh_target offers=/1.11.31.41.76/1.11.31.42.25 "
                             "baseline=1/41/0/1/5/-1 partner_first=- best=1/42/0/0.75/4.75/-1")
        parsed = read([marker],choice,8)
        self.assertNotIn("partner_first",parsed)
        self.assertIsNone(parsed["best"]["net_damage"])
        self.assertEqual(42,parsed["best"]["target"])
