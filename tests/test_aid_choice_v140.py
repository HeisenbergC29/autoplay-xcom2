"""Point 11. Execute Aid target ranking, typed AP spending and the two native order boundaries."""
from copy import deepcopy
from itertools import permutations
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_aid_timing as aid
import test_aid_exposure_v94 as exposure
import test_contact_choice_v139 as orders
import test_reload_reserve_v58 as reload
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment, RouteCandidateArray
from test_ui_gating import function_body
from uc_math import load_uc_function

ECONOMY = reload.ECONOMY.read_text()
MAIN = aid.DECISION
ref = aid.ref
cost = reload.ReloadReserveTests.cost


def bind_points(t):
    """Reuse the typed movement and non-movement readers, forwarding private array copies."""
    t.X2AbilityCost_ActionPoints = lambda obj:obj if getattr(obj,"kind","")=="AP" else None
    env = dict(vars(t), MakePoints=RouteCandidateArray,
               MeetsPointRequirement=load_uc_function(reload.ECONOMY,"MeetsPointRequirement"))
    check, _ = reload.bind_movement_points(env)
    t.APX_MissionPlanner.CanAttackWithActionPoints = check
    body = aid.expose(function_body(ECONOMY,"ProjectAfterAction"),"RemainingPoints")
    project = reload.compile_actual("ProjectAfterAction","Ability,UnitState,RemainingPoints,bFromRemaining=False",
                                    body,env)

    def spend(ability,unit,points,carried=False,quickdraw=False):
        """Pass the output of one UC cost projection into the next projection by value."""
        ok, remaining = project(ability,unit,RouteCandidateArray(points),carried,quickdraw)
        points[:] = remaining
        return ok
    t.APX_ActionEconomy.ProjectAfterAction = spend


def bind_followup(t):
    """Translate both real sequence readers, keeping the native cache, target and cost gates."""
    economy = t.APX_ActionEconomy
    body = function_body(ECONOMY,"GetRetainedAttack")
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.",r"\1.",body)
    body = "Cache=NS(); ActionCount=0; TargetCount=0;" + body
    body = aid.expose(body,"FollowUpAbilityID,FollowUpTargetID,FollowUpValue")
    env = dict(vars(t),ProjectAfterAction=economy.ProjectAfterAction,
               IsSupportedPreparation=load_uc_function(reload.ECONOMY,"IsSupportedPreparation"),
               HasVisibleRulerReaction=economy.HasVisibleRulerReaction)
    params = "UnitState,Preparation,VisibleEnemies,FollowUpAbilityID,FollowUpTargetID,FollowUpValue"
    economy.GetRetainedAttack = compile_fragment("GetRetainedAttack",params+",Driver=None,FocusID=0,CivilianMargin=-1",body,env)
    body = function_body(ECONOMY,"ScoreWithRetainedAttack")
    body = re.sub(r"if \(PreparationValue <= 0.0 \|\| !GetRetainedAttack\((.*?)\)\)",
                  r"if (PreparationValue <= 0.0) return PreparationValue; "
                  r"ok,FollowUpAbilityID,FollowUpTargetID,FollowUpValue=GetRetainedAttack(\1); if (!ok)",
                  body,flags=re.S)
    args = params.replace("Preparation,","Preparation,PreparationValue,")
    economy.SequenceWithOutputs = compile_fragment("SequenceWithOutputs",args+",FocusID=0,CivilianMargin=-1",
        aid.expose(body,"FollowUpAbilityID,FollowUpTargetID,FollowUpValue"), vars(economy))
    economy.ScoreWithRetainedAttack = lambda *values: economy.SequenceWithOutputs(*values)[0]


def offer(number,*targets):
    """Build one current native input, preserving the original target indices."""
    return NS(AbilityObjectRef=ref(number),bInputTriggered=True,AvailableCode="AA_Success",bFreeAim=False,
              AvailableTargets=UCArray(NS(PrimaryTarget=ref(uid),AdditionalTargets=UCArray()) for uid in targets))


class Encounter:
    """One visible threat, a traveler, a specialist and optionally another exposed recipient."""

    def __init__(self,points=("standard","standard"),targets=(12,11),fixture=None):
        """Only native observations and single-attack scores are supplied by doubles."""
        self.f = f = fixture or aid.AidChoice()
        if fixture is None:
            f.setUp()
        self.t = t = f.t
        f.exposed.update({0:24,1:0})
        f.source.ActionPoints = UCArray(points)
        f.source.ap = len(points)
        move_cost = cost(bMoveCost=True,types=("standard","move","momentum"))
        move_cost.Class = "X2AbilityCost_ActionPoints"
        for unit in (f.source,f.mover,f.other):
            unit.bRemoved = unit.bRemovedFromPlay = False
            unit.NumActionPoints = lambda u=unit:len(u.ActionPoints)
            unit.IsConcealed = lambda:False
            unit.FindAbility = lambda name,u=unit:ref(100+u.ObjectID)
            f.objects[100+unit.ObjectID] = NS(ObjectID=100+unit.ObjectID,OwnerStateObject=unit.GetReference(),
                                              bRemoved=False,GetMyTemplateName=lambda:"StandardMove",
                                              GetMyTemplate=lambda:NS(AbilityCosts=UCArray([move_cost])))
        f.action = offer(99,*targets)
        self.rows = {11:UCArray([f.action,offer(111)]),12:UCArray([offer(112)]),13:UCArray()}
        self.ammo = 1
        self.blocked = set()
        self.pawn = NS(Pauser=None)
        self.current_player = 1
        self.cast,self.move = Mock(return_value=object()),Mock(return_value=True)
        t.XWORLD.NumRebuilds = 0
        t.TACTICALRULES.GetGameRulesCache_Unit = self.cache
        t.TACTICALRULES.GetCachedUnitActionPlayerRef = lambda:ref(1)
        t.TACTICALRULES.GetLocalClientPlayerObjectID = lambda:self.current_player
        t.CanUseAction = lambda u,a,i:a.AbilityObjectRef.ObjectID not in self.blocked
        t.APX_CombatPlanner.AttackAbilities = UCArray(["StandardShot","PistolStandardShot"])
        t.APX_CombatPlanner.AdditionalTargetsAreSafe = lambda _u,row,_v:not row.AdditionalTargets
        t.APX_CombatPlanner.ScoreAttack = lambda shot,*_:shot.value
        t.APX_CombatPlanner.RetainedStandardPrice = lambda soldier, shot, *_: shot.value
        cast_cost = cost(types=("standard","runandgun","skirmisherinterrupt"))
        f.template.AbilityCosts = UCArray([cast_cost])
        f.template.CanAfford = lambda *_:("AA_Success" if any(
            p in cast_cost.AllowedTypes for p in f.source.ActionPoints) else "AA_NoActionPoints")
        f.aid.OwnerStateObject = ref(11)
        f.aid.ObjectID,f.aid.bRemoved = 99,False
        f.aid.IsCoolingDown = lambda:False
        f.aid.CanActivateAbility = lambda u:f.template.CanAfford(f.aid,u)
        bind_points(t)
        bind_followup(t)
        self.map = orders.comparison(t.XWORLD,XCOMHISTORY=f.h,TACTICALRULES=t.TACTICALRULES,
            Squad=NS(IsLocalSoldier=lambda u,p:u.GetAssociatedPlayerID()==p))
        self.index = f.h.GetCurrentHistoryIndex()

    def cache(self,unit,cache):
        """Give both the timing and submission readers the same owner-stamped native offers."""
        cache.UnitObjectRef = unit
        cache.LastUpdateHistoryIndex = self.f.h.GetCurrentHistoryIndex()
        cache.AvailableActions = self.rows[unit.ObjectID]
        return True

    def shot(self,number=80,value=41,points=1,free=False,ends=True):
        """Install an owned direct firearm whose current ammunition and typed cost can change."""
        template = NS(AbilityCosts=UCArray([cost(points=points,types=("standard",),consume_all=ends,free=free)]),
                      CanAfford=lambda *_:"AA_Success" if self.ammo>0 else "AA_NoAmmo",
                      AbilityToHitCalc=NS(IsA=lambda _:False),TargetingMethod=None,AbilityMultiTargetStyle=None,
                      AbilityTargetStyle=NS(IsA=lambda _:False))
        self.f.objects[number] = NS(ObjectID=number,OwnerStateObject=ref(11),bRemoved=False,value=value,
            GetMyTemplate=lambda:template,GetMyTemplateName=lambda:"StandardShot")
        row = offer(number,50)
        self.rows[11].append(row)
        return row

    def choose(self,remember=True):
        """Run the regular support scan before projecting one competing blue movement order."""
        f,t = self.f,self.t
        self.index = f.h.GetCurrentHistoryIndex()
        # The v94 fixture's defensive risk double reads t.Contacts on the ordinary branch.
        t.ReadContacts(f.source,f.visible,t.Contacts,t.PossibleReactions)
        slot,self.initial = exposure.scan_support(f)
        if slot<0:
            return None
        if remember:
            t.RememberMove(f.mover,UCArray([10,30,11]),26,"blue")
        self.before = deepcopy(f.action)
        self.order = t.ApplyAidTiming(t,self.index,f.visible,f.source,self.before,slot,self.initial,UCArray(),"")
        move,actor,slot,score,path,_ = self.order
        if move:
            return "move",actor.ObjectID,score,path
        return "cast",self.before.AvailableTargets[slot].PrimaryTarget.ObjectID,score,path


class AidSequence(unittest.TestCase):
    """Compare the same route with and without points left for the specialist to seek cover."""

    def test_last_point_and_next_shot(self):
        """A reachable tile before the cast does not protect a caster who spends every AP."""
        for ids in ((12,11),(11,12)):
            for points,gun,expected in ((1,False,29.44),(2,True,55.72),(2,False,None)):
                with self.subTest(targets=ids,ap=points,shot=gun):
                    case = Encounter(("standard",)*points,ids)
                    if gun:
                        case.shot()
                    kind,uid,value,path = case.choose()
                    self.assertAlmostEqual(case.initial,57.4 if gun else 32.8)
                    self.assertEqual(["standard"]*points,case.f.source.ActionPoints)
                    if expected is None:
                        self.assertEqual(("move",12,26,[10,30,11]),(kind,uid,value,path))
                        continue
                    self.assertEqual(("cast",11,[]),(kind,uid,path))
                    self.assertAlmostEqual(expected,value)
                    basis = "shot_spends_last_ap" if gun else "cast_spends_last_ap"
                    self.assertEqual(basis,case.t.OtherBasis)
                    self.assertEqual((80,50,41,0) if gun else (0,0,0,-1),
                        (case.t.AttackID,case.t.AttackTargetID,case.t.AttackValue,case.t.AfterShot))
                    self.assertIn("other_basis="+basis,case.f.records[-1][1])

    def test_transit_wins_even_with_safe_arrival(self):
        """The observed arm is in the middle of the path and the specialist remains exposed."""
        case = Encounter()
        case.shot()
        case.f.arm()
        case.f.sight = {30}
        self.assertEqual(("cast",12,57.4,[]),case.choose())
        self.assertEqual(("observed_arm","protect_transit"),(case.t.Reaction,case.t.Reason))

    def test_other_recipient_keeps_single_shot(self):
        """A stationary third recipient can win with a single retained follow-up in either scan order."""
        for ids in permutations((12,13,11)):
            case = Encounter(targets=ids)
            case.f.exposed[20] = 27
            case.shot()
            case.shot(81,40)
            kind,uid,value,_ = case.choose()
            self.assertEqual(("cast",13),(kind,uid))
            self.assertAlmostEqual(41 + (16 + 27*1.4*.4)*.5,value)
            self.assertEqual(80,case.t.AttackID)

    def test_unavailable_followup(self):
        """An unusable current offer or incompatible post-cast AP cannot consume a move."""
        for cause in ("empty","expensive","typed","blocked","unsafe","removed","different","no_target"):
            with self.subTest(cause=cause):
                case = Encounter(("standard","move") if cause=="typed" else ("standard","standard"))
                row = case.shot(points=2 if cause=="expensive" else 1)
                if cause=="empty":
                    case.ammo = 0
                elif cause=="blocked":
                    case.blocked.add(80)
                elif cause=="unsafe":
                    row.AvailableTargets[0].AdditionalTargets.append(ref(11))
                elif cause=="removed":
                    case.f.objects[80].bRemoved = True
                elif cause=="different":
                    case.f.objects[80].OwnerStateObject = ref(12)
                elif cause=="no_target":
                    row.AvailableTargets.clear()
                self.assertEqual("move",case.choose()[0])
                self.assertEqual((0,0),(case.t.AttackID,case.t.AttackValue))

    def test_typed_movement_after_spending(self):
        """Only live StandardMove metadata can rule out a nonempty pool of special points."""
        for spare in ("move","momentum","runandgun","attack_only"):
            case = Encounter(("standard",spare))
            kind,uid,_,_ = case.choose()
            if spare=="attack_only":
                self.assertEqual(("cast",11,"cast_no_move_ap"),(kind,uid,case.t.OtherBasis))
            else:
                self.assertEqual(("move",12),(kind,uid))
            self.assertEqual(["standard" if spare=="runandgun" else spare],case.t.CastPoints)
        case = Encounter(("standard","special","standard"))
        case.shot(ends=False)
        self.assertEqual(("cast",11),case.choose()[:2])
        self.assertEqual("shot_no_move_ap",case.t.OtherBasis)
        self.assertEqual(["standard","special"],case.t.CastPoints)
        case.f.objects[111].bRemoved = True
        self.assertFalse(case.t.NoMovePoints(case.f.source,UCArray(["special"])))

    def test_free_weak_and_spare_point(self):
        """A free shot, an unhelpful shot or an unspent third point leaves the escape in play."""
        for count,free,ends,score in ((2,True,True,41),(2,False,True,5),(3,False,False,41)):
            case = Encounter(("standard",)*count)
            case.shot(value=score,free=free,ends=ends)
            self.assertEqual("move",case.choose()[0])
            self.assertEqual(1,case.t.PossibleCover)
            self.assertEqual(0 if ends and not free else 1,case.t.AfterShot)

    def test_defense_sensitive_contact_only(self):
        """Filter pure blast, duplicate and mixed contacts before both ranking passes."""
        for upgrade in (False,True):
            case = Encounter()
            case.f.aim.bIndirectFire = True
            case.f.source.upgrade = upgrade
            self.assertIsNone(case.choose())
        for order in ((50,60,50),(60,50,60)):
            case = Encounter()
            f = case.f
            case.shot()
            blast = NS(Class="X2AbilityToHitCalc_StandardAim",bIndirectFire=True,
                       bGuaranteedHit=False,bMultiTargetOnly=False,bReactionFire=False)
            f.objects[60] = NS(ObjectID=60,IsMeleeOnly=lambda:False,bRemovedFromPlay=False,Abilities=UCArray([ref(61)]))
            f.objects[61] = NS(OwnerStateObject=ref(60),bRemoved=False,
                GetMyTemplate=lambda:NS(AbilityToHitCalc=blast,bIsPassive=False,Hostility="offensive"))
            f.visible[:] = [ref(i) for i in order]
            f.t.APX_CombatPlanner.IsVisibleHostile = lambda s,u,v:u is not None and u.ObjectID in (50,60)
            self.assertEqual(("cast",11),case.choose()[:2])
            self.assertEqual([50],[r.ObjectID for r in f.t.Contacts])
            self.assertAlmostEqual(57.4,case.initial)

    def test_unknown_never_certifies_movement(self):
        """The known direct shot remains relevant even if another attack or contact is unresolved."""
        for uncertain in ("attack","unit","overflow"):
            case = Encounter()
            f = case.f
            if uncertain=="attack":
                f.enemy.Abilities.AddItem(ref(52))
                self.assertEqual(-2,f.t.DefenseMode(f.enemy))
            elif uncertain=="unit":
                f.visible.append(ref(500))
            else:
                f.visible *= 17
                self.assertIsNone(case.choose())
                continue
            self.assertEqual(("cast",12),case.choose()[:2])
            self.assertEqual("incomplete_contacts",f.t.Reason)
            self.assertIn(-1,f.t.PossibleReactions)

    def test_no_cast_on_existing_effect_or_invalid_move(self):
        """Exclude an already protected caster and an over-budget tile in the middle of a path."""
        case = Encounter(("standard",))
        case.f.source.IsUnitAffectedByEffectName = lambda _:True
        self.assertEqual("move",case.choose()[0])
        case = Encounter()
        case.f.mover.cache.GetCacheOriginAndMaxCost = lambda:(10,5)
        case.f.mover.cache.GetPathCostToTile = lambda tile:6 if tile==30 else 4
        self.assertEqual(("cast",12),case.choose()[:2])
        self.assertFalse(case.t.bRouteCompared)

    def test_equal_shots_and_rejected_cache(self):
        """Use stable attack identities and reject stale/foreign cache rows in either order."""
        for ids in ((81,80),(80,81)):
            case = Encounter()
            for uid in ids:
                case.shot(uid)
            case.choose()
            self.assertEqual(80,case.t.AttackID)
        for attribute,value in (("LastUpdateHistoryIndex",1),("UnitObjectRef",ref(12))):
            case = Encounter()
            case.shot()
            def stale(unit,cache):
                """Change only the last native cache stamp."""
                case.cache(unit,cache)
                setattr(cache,attribute,value)
                return True
            case.t.TACTICALRULES.GetGameRulesCache_Unit = stale
            self.assertEqual("move",case.choose()[0])
            self.assertEqual(0,case.t.AttackID)
            self.assertFalse(case.t.MoveRejected(case.f.source))

    def test_self_route_does_not_spend_a_retained_attack(self):
        """A stationary sequence wins over moving the specialist away from a legal shot."""
        case = Encounter(targets=(11,12))
        case.f.exposed.update({0:34,10:22})
        case.shot()
        case.t.RememberMove(case.f.source,UCArray([0,1]),21,"self")
        self.assertEqual(("cast",11),case.choose()[:2])
        self.assertEqual(("preserve_attack",80,50),(case.t.Reason,case.t.AttackID,case.t.AttackTargetID))
        self.assertEqual(["standard"],case.t.CastPoints)
        self.assertEqual(0,case.t.AfterShot)


def submission(case, player_id=1, review=None):
    """Run MakeDecision's joint recheck and actual selected call, with the engine replaced."""
    begin = MAIN.index("bCheckAid =")
    gate = MAIN[begin:orders.mobility_start()]
    if review is not None:
        gate += MAIN[MAIN.index("if (bObservedAid",begin):MAIN.index("if (PoisonExitOffers",begin)]
        gate = gate.replace("class'APX_AidReview'.static.", "Review.")
    move,actor,slot,score,path,_ = case.order
    if move:
        start = MAIN.index("MoveAPBefore = BestUnit.NumActionPoints();",begin)
        end = MAIN.index(";",MAIN.index("bSuccess = PC.GameStateMoveUnitSingle",start))
        dispatch = MAIN[start:end+1]
    else:
        start = MAIN.index("if (bCheckApproach && (!Approach.CurrentMap()", MAIN.index("bSuccess = PC.GameStateMoveUnitSingle"))
        final = MAIN[start:MAIN.index("if (FireOrder != none",start)]
        call = MAIN.index("SubmittedContext = class'XComGameStateContext_Ability'")
        dispatch = final + MAIN[call:MAIN.index(";",call)+1].replace("class'XComGameStateContext_Ability'.static.","Native.")
    t = case.t
    current = compile_fragment("CurrentFireDecision","HistoryIndex,PlayerID",
        function_body(aid.CONTROLLER,"CurrentFireDecision"),dict(vars(t),WorldInfo=case.pawn))
    env = dict(vars(t),Review=review,bObservedAid=review is not None,
        ConeReview=None,ConeTeam=None,BestUnit=actor,BestAction=case.before,BestTargetIndex=slot,BestPath=path,
        BestLocations=UCArray(),BestScore=score,BestMovePlanner="mission" if move else "",
        bArea=False,bMove=move,bSelectedRoute=False,bCoordinateOpening=False,bContactReactionSelected=False,
        AmbushOutcome="",PlayerRef=ref(player_id),FocusHistoryIndex=case.index,Approach=case.map,AidTiming=t,
        DecisionInterval=0.1,CurrentFireDecision=current,OrderGuard=None, PermitSubmission=lambda *_:True,
        PC=NS(m_kPathingPawn=NS(ClearAllWaypoints=lambda:None),GameStateMoveUnitSingle=case.move),
        Native=NS(ActivateAbility_ReturnContext=case.cast))
    env.setdefault("PullView", None)
    return compile_fragment("Submit","RejectedContactFrame",gate+dispatch,env)(None)


class AidDispatch(unittest.TestCase):
    """Preserve control, target slot and the native order boundary after the squad comparison."""

    def test_one_cast_with_or_without_recording(self):
        """Changing recording alone cannot change a redirect or issue the retained shot."""
        for recording in (False,True):
            case = Encounter()
            case.shot()
            if not recording:
                case.t.MissionRecorder = None
            self.assertEqual(("cast",11),case.choose()[:2])
            submission(case)
            case.cast.assert_called_once_with(case.before,1,[])
            case.move.assert_not_called()
            self.assertEqual(recording,bool(case.f.records))
            self.assertEqual(1,case.ammo)

    def test_one_move_then_reassess(self):
        """One native blue, no precommitted Aid. A new visible result changes the target."""
        case = Encounter()
        self.assertEqual("move",case.choose()[0])
        submission(case)
        case.move.assert_called_once()
        self.assertEqual([10,30,11],case.move.call_args.args[1])
        case.cast.assert_not_called()
        self.assertEqual(10,case.f.mover.TileLocation)
        # A separate committed observation reports the traveler behind cover.
        later = Encounter()
        later.f.h.add(None)
        later.t.DetonationCaptureFrame = later.f.h.frames[-1]
        later.f.mover.TileLocation = 11
        self.assertEqual(("cast",11),later.choose(remember=False)[:2])
        submission(later)
        later.cast.assert_called_once_with(later.before,1,[])
        later.move.assert_not_called()

    def test_changed_offer_or_control(self):
        """Cancel either replacement on a stale frame, control loss or a changed cast."""
        for moving in (False,True):
            case = Encounter()
            if not moving:
                case.shot()
            self.assertEqual("move" if moving else "cast",case.choose()[0])
            f,t = case.f,case.t
            recipient = f.mover if moving else f.source
            # Reuse a single planned order and restore each input independently.
            # No rejected attempt can spend AP or advance the observed frame.
            for obj,attr,changed in (
                    (t,"bEnabled",False),(case.pawn,"Pauser",object()),(case,"current_player",3),
                    (t,"DetonationCaptureFrame",object()),(t.XWORLD,"NumRebuilds",1),
                    (f.source,"ActionPoints",UCArray()),(f.aid,"IsCoolingDown",lambda:True),
                    (f.action,"AvailableTargets",UCArray(reversed(f.action.AvailableTargets))),
                    (recipient,"IsUnitAffectedByEffectName",lambda _:True),
                    (f.action,"AvailableCode","AA_NoActionPoints"),(case,"blocked",{99})):
                with self.subTest(field=attr,moving=moving), patch.object(obj,attr,changed):
                    submission(case)
                    case.cast.assert_not_called()
                    case.move.assert_not_called()

    def test_superseding_order_is_independent(self):
        """A detonation escape or a new owner's order never inherits this Aid check."""
        case = Encounter()
        case.choose()
        f,t = case.f,case.t
        self.assertTrue(t.MatchesOrder(f.mover,f.action,True,"mission"))
        self.assertFalse(t.MatchesOrder(f.mover,f.action,True,"detonation"))
        self.assertFalse(t.MatchesOrder(f.source,offer(123,12),False,""))
        self.assertFalse(t.MatchesOrder(f.other,f.action,False,""))
        case.rows[12][0].AvailableCode = "AA_UnitIsImmobilized"
        submission(case)
        case.move.assert_not_called()
        case.cast.assert_not_called()
