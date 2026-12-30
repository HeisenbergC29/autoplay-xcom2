"""#140: run actual installed poison reader, route gates and one preparation comparison.

Native history, positions, paths, AP responses and LOS are controlled fixtures;
no game replay, enemy readiness or forecasted native hit list is asserted.
"""
from decision_flow import decision_flow
from dataclasses import dataclass
from math import sqrt
import os
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import struct
import unittest

import test_poison_field_facts as facts
import test_routine_contact_budget_v55 as previous
from test_live_unit_stats import UCArray, UnitFixture
from test_ui_gating import function_body
from uc_math import load_uc_function


SOURCE=previous.MISSION.with_name("APX_PreContactPoison.uc")


@dataclass(frozen=True)
class Vector:
    """Native world-vector arithmetic for the controlled metric geometry."""
    X: float
    Y: float=0
    Z: float=0

    def __add__(self, other):
        """Add two positions component by component."""
        return type(self)(self.X+other.X,self.Y+other.Y,self.Z+other.Z)

    def __sub__(self, other):
        """Compute the native displacement."""
        return type(self)(self.X-other.X,self.Y-other.Y,self.Z-other.Z)

    def __mul__(self, scale):
        """Scale world units to meters."""
        return type(self)(self.X*scale,self.Y*scale,self.Z*scale)

    def cross(self, other):
        """Apply the native vector cross product for the two circle intersections."""
        return type(self)(self.Y*other.Z-self.Z*other.Y, self.Z*other.X-self.X*other.Z,
                      self.X*other.Y-self.Y*other.X)

    def squared(self):
        """Return the squared Euclidean norm."""
        return self.X**2+self.Y**2+self.Z**2


def float32(value):
    """Round one scalar to IEEE-754 binary32 without a third-party dependency."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


@dataclass(frozen=True)
class Float32Vector(Vector):
    """Model single-precision vector arithmetic, not the entire native VM."""

    def __post_init__(self):
        """Round vector inputs and the results of inherited vector operations."""
        for component in ("X", "Y", "Z"):
            object.__setattr__(self, component, float32(getattr(self, component)))

    def __mul__(self, scale):
        """Round the scalar multiplier before native-style component scaling."""
        return super().__mul__(float32(scale))

    def squared(self):
        """Round each square and addition as a single-precision dot product."""
        x,y,z = (float32(v*v) for v in (self.X,self.Y,self.Z))
        return float32(float32(x+y)+z)


class Tile(int):
    """One-row world-unit coordinate with the native tile height field."""

    @property
    def X(self):
        """Return the synthetic world coordinate for dispatch diagnostics."""
        return int(self)

    @property
    def Y(self):
        """All fixture tiles occupy one row."""
        return 0

    @property
    def Z(self):
        """All default sample tiles share one level."""
        return 0


def preparation_scan():
    """Initialize the UC-local counters and per-read memoized references."""
    return NS(Inputs=0, Ready=0, Eligible=0, Checked=0, Prefix=0, ReactionLanes=0,
              bReaction=False, bLimit=False, Grants=UCArray(), SeenIDs=UCArray(), Linked=UCArray(),
              CheckedReady=UCArray(), CheckedNoTargets=UCArray())


def compile_actual(name,args,body,env):
    """Translate only the real new helper/controller statements and out boundaries."""
    body=re.sub(r"class'APX_UnitStats'\.const\.(\w+)",r"Facts['\1']",body)
    body=body.replace("class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER","WorldUnitsToMeters")
    body=body.replace("Separation cross vect(0,0,1)", "Separation.cross(Vector(0,0,1))")
    body=body.replace("vect(0,0,1)", "Vector(0,0,1)").replace("vect(0,0,0)", "Vector(0,0,0)")
    for cls,alias in (("APX_UnitStats","Stats"),("APX_CombatPlanner","Combat"),
                      ("APX_MissionPlanner","Mission"),("APX_PreContactPoison","Poison"),
                      ("APX_FlankForecast","Flank"),("APX_FullIntel","Intel")):
        body=body.replace("class'"+cls+"'.static.",alias+".")
    for variable,array,start in (("Index","AbilityIDs","0"),("FirstIndex","Positions","0"),
                                  ("SecondIndex","Positions","FirstIndex + 1"), ("FirstIndex","Points","0"),
                                  ("SecondIndex","Points","FirstIndex + 1")):
        body=body.replace(f"for ({variable} = {start}; {variable} < {array}.Length; ++{variable})",
                          f"for {variable} in range({start},{array}.Length)")
    body = body.replace("for (Sample = 0; Sample < Count; ++Sample)", "for Sample in range(Count)")
    body = body.replace("Reachable[(Sample * (Reachable.Length - 1)) / Max(1, Count - 1)]",
                        "Reachable[(Sample * (Reachable.Length - 1)) // Max(1, Count - 1)]")
    body=body.replace("foreach \x60XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', FriendUnit)",
                      "for FriendUnit in Roster")
    body=body.replace("class'APX_FlankForecast'.const.Damage", "Flank.Damage")
    body=body.replace("class'X2Effect_ReserveOverwatchPoints'.default.ReserveType", "DefaultReservePoint")
    body=body.replace("class'X2CharacterTemplateManager'.default.StandardActionsPerTurn", "StandardActionsPerTurn")
    body=body.replace("class'X2CharacterTemplateManager'.default.StandardActionPoint", "StandardActionPoint")
    body=re.sub(r"class'(X2\w+)'", r'"\1"', body)
    body=body.replace("local array<int> AbilityIDs, SourceIDs, Status;",
                      "local array<int> AbilityIDs; local array<int> SourceIDs; local array<int> Status;")
    body=body.replace("local PoisonEnvelope Envelope;", "")
    body=body.replace("local OwnPosition Entry;", "")
    body=body.replace("Envelope.CasterMeters =","Envelope = MakeStruct(); Envelope.CasterMeters =")
    body=body.replace("Entry.UnitID = ","Entry = MakeStruct(); Entry.UnitID = ")
    # Python needs the explicit default of the UC local int.
    body=body.replace("local int FirstIndex, SecondIndex, Count;","Count = 0;")

    def concat(match):
        """Preserve the actual diagnostic strings and field order."""
        parts=re.split(r"\s*([@$])\s*",match[2])
        result="str("+parts[0]+")"
        for op,part in zip(parts[1::2],parts[2::2]):
            result+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
        return match[1]+result+";"
    body=re.sub(r"(\b(?:Reason|PreContactEvidence|BestMissionContactEvidence|Gate|Evidence|WeaponEvidence|Observation)\s*=(?!=)\s*)([^;{}]*[@$][^;{}]*);",
                concat,body)
    body=re.sub(r"bPreContactChoice = Poison.ComparePreparation\((.*?)\);",
                r"bPreContactChoice, PreContactComparedScore, PreContactReason, RemainingContactLOS, iUseAlternatePreContact = Poison.ComparePreparation(\1);",
                body,flags=re.S)
    if name == "FindGrantedReaction":
        body = "WeaponRef = MakeStruct();" + body
    if name == "FindPreparationReaction":
        body = body.replace("while (Scan.Prefix < Soldier.Abilities.Length && Scan.Prefix < PreparationReactionLimit)",
                            "for _ in range(Scan.Prefix, Min(Soldier.Abilities.Length, PreparationReactionLimit))")
    if name == "ReadPreparationInputs":
        # UC writes through the out parameter. Mutate the caller's fixture array as well.
        body = body.replace("PointsAfterBlue = Soldier.ActionPoints;", "PointsAfterBlue[:] = Soldier.ActionPoints;")
        body = "if (Scan == none) Scan = MakeScan();" + body
    if name == "HasPreparationWeaponLane":
        body = "Visibility = MakeStruct();" + body
        body = re.sub(r"return (true|false);", r"return (\1, RemainingLOS);", body)
    if name == "ReadPreparationWeaponOptions":
        body = "Cache = MakeStruct(); Scan = MakeScan();" + body
        body = re.sub(r"if \(HasPreparationWeaponLane\((.*?)\)\)",
                      r"bHasLane, RemainingLOS = HasPreparationWeaponLane(\1); if (bHasLane)", body, flags=re.S)
        body = re.sub(r"return (-1|Options);", r"return (\1, RemainingLOS, Observation, LaneCandidates);", body)
    if name == "PreservesPreparationAction":
        body = body.replace("FirstOptions = ReadPreparationWeaponOptions(",
                            "FirstOptions, RemainingLOS, FirstRead, _ = ReadPreparationWeaponOptions(")
        body = body.replace("AlternateOptions = ReadPreparationWeaponOptions(",
                            "AlternateOptions, RemainingLOS, OtherRead, _ = ReadPreparationWeaponOptions(")
        body = 'FirstRead = ""; OtherRead = "";' + body
        body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS, WeaponEvidence);", body)
    if name == "CollectPoisonEnvelopes":
        body = "ReturnCount = IncompleteSources != none;" + body
        env = dict(env, Collected=lambda ok, count, requested: (ok, count) if requested else ok)
        body = re.sub(r"return ([^;]+);", r"return Collected(\1, IncompleteSources, ReturnCount);", body)
    if name == "PeakPoisonExposure":
        body = "Best = MakeStruct();" + body.replace("Point.UnitID =", "Point = MakeStruct(); Point.UnitID =")
    if name == "PreferAlternatePreparation":
        body = 'WeaponEvidence = "";' + body
        body = body.replace("bPreserves = PreservesPreparationAction(",
                            "bPreserves, RemainingLOS, WeaponEvidence = PreservesPreparationAction(")
        body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS, Reason);", body)
    if name == "ComparePreparation":
        body = "IncompleteSources = 0;" + body
        body = re.sub(r"if \(!CollectPoisonEnvelopes\((.*?)\)\)",
                      r"bCollected, IncompleteSources = CollectPoisonEnvelopes(\1); if (!bCollected)", body, flags=re.S)
        body = re.sub(r"if \(PreferAlternatePreparation\((.*?)\)\)",
                      r"bUse, RemainingLOS, Reason = PreferAlternatePreparation(\1); if (bUse)", body, flags=re.S)
    if name == "ReadShortWeaponOnce":
        body = body.replace("local ShortWeaponRead Row;", 'Row = MakeStruct(Detail="", Lanes=0);')
        body = body.replace("Row.Options = ReadPreparationWeaponOptions(",
                            "Row.Options, RemainingLOS, Row.Detail, Row.Lanes = ReadPreparationWeaponOptions(")
        body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
    if name == "CollectShortPreparationPairs":
        body = body.replace("local bool bSharedPair, bBluePartner, bOptionsUnavailable;",
                            "bSharedPair = false; bBluePartner = false; bOptionsUnavailable = false;")
        body = body.replace("local bool bShooterLaneUnconfirmed, bPartnerLosesAction, bNoPartnerOption;",
                            "bShooterLaneUnconfirmed = false; bPartnerLosesAction = false; bNoPartnerOption = false;")
        body = body.replace("CandidatePair.Shooter =", "CandidatePair = MakeStruct(); CandidatePair.Shooter =")
        body = re.sub(r"(\w+) = ReadShortWeaponOnce\(", r"\1, RemainingLOS = ReadShortWeaponOnce(", body)
        body = re.sub(r"return (true|false);", r"return (\1, RemainingLOS, Gate, PairTrace);", body)
    if name == "ConfirmShortPreparationAction":
        body = body.replace("local string EndpointRead;", 'EndpointRead = "";')
        body = body.replace("PartnerOptions = ReadPreparationWeaponOptions(",
                            "PartnerOptions, RemainingLOS, EndpointRead, _ = ReadPreparationWeaponOptions(")
        body = re.sub(r"return (true|false);", r"return (\1, RemainingLOS, Gate, WeaponEvidence);", body)
    if name == "SelectShortPreparationTile":
        body = body.replace("local bool bMissingCache;", "bMissingCache = false; Gain = 0.0; CandidateGoal = 0;")
        body = body.replace("Slots / RemainingMovers", "Slots // RemainingMovers")
        body = body.replace("Index = Mission.RankShortPreparationTile(",
                            "Index, Gain, CandidateGoal, Gate = Mission.RankShortPreparationTile(")
        body = re.sub(r"return ([^;]+);", r"return (\1, EndpointsChecked, Gate);", body)
    # Adapt the one actual retry's native out arguments without changing its gate.
    body=re.sub(r"if \(Mission.TryFinishBudgetPreparation\((.*?), ExplosionSnapshot\)\)",
                r"bBudgetClear, RemainingRoutineContactChecks, RemainingContactTiles, RemainingContactLOS, RemainingTempoCoverChecks, PreContactEvidence, PreContactRetryStage = Mission.TryFinishBudgetPreparation(\1); if (bBudgetClear)",
                body,flags=re.S)
    return previous.compile_fragment(name,args,body,env)


class PreContactPoisonTests(unittest.TestCase):
    """Tests of every helper and the existing actual controller decision gates."""

    def setUp(self):
        """Use #145's real reader and eight hostiles in the shared contact fixture."""
        self.facts=facts.PoisonFieldTests()
        self.facts.setUp()
        self.reader=self.facts.fixture
        poison = facts.loaded("RenamedPersistentField")
        poison.AbilityCosts = UCArray()
        self.facts.install(101,poison)
        self.enemy=self.reader.enemy
        self.opener=self.reader.own
        self.preparer=UnitFixture(12,"OtherSoldier")
        self.reader.history.objects[12]=self.preparer
        self.roster=[self.opener,self.preparer,self.enemy,self.reader.other]
        self.enemy.TileLocation=Tile(640)
        self.reader.other.TileLocation=Tile(12000)
        for n in range(6):
            other=UnitFixture(30+n,"UnknownHostile",2,"Alien")
            other.TileLocation=Tile(14000+1000*n)
            other.Abilities=UCArray()
            other.InventoryItems=UCArray()
            self.reader.history.objects[other.ObjectID]=other
            self.reader.allowed.append(other.ObjectID)
            self.roster.append(other)
        self.opener.TileLocation=Tile(0)
        self.preparer.TileLocation=Tile(96)
        for unit in self.roster:
            self.prepare_unit(unit)
        self.history=self.reader.history
        self.history.GetGameStateFromHistory = Mock(return_value=object())
        self.history.GetGameStateForObjectID.side_effect=lambda oid,return_type="reference",history_index=None: \
            self.history.lookup(oid,return_type,self.history.index if history_index is None else history_index)
        self.route=previous.RoutineContactBudgetTests()
        self.route.setUp()
        self.route.fixture.detectors={u.ObjectID:u for u in self.roster if u.GetTeam()=="Alien"}
        self.refs=UCArray([NS(ObjectID=oid) for oid in self.route.fixture.detectors])
        self.route.fixture.refs=self.refs
        self.world=NS(GetPositionFromTileCoordinates=lambda tile:Vector(float(tile),0,tile.Z*96),
                      IsTileOutOfRange=lambda _:False)
        self.weapon_caches = {}
        self.blocked_weapon_positions = set()
        self.weapon_sight = Mock(side_effect=self.read_weapon_sight)
        self.world.CanSeeTileToTile = self.weapon_sight
        self.legal_move=True
        self.urgent=False
        self.poison_escape=False
        self.read_fields=Mock(side_effect=self.facts.uc["ReadUnitPoisonFields"])
        self.env=dict(Facts=self.facts.uc,WorldUnitsToMeters=1/64,
                      XCOMHISTORY=self.history,XWORLD=self.world,Roster=self.roster,
                      XComGameState_Unit=lambda x:x,XGUnit=lambda x:x,
                      Stats=NS(ReadUnitPoisonFields=self.read_fields),
                      Combat=NS(IsReclaimableControlledSquadmate=lambda *_:False,
                                IsVisibleHostile=lambda own, foe, _: own.GetTeam()!=foe.GetTeam()),
                      Mission=NS(HasLegalMove=lambda _:self.legal_move,
                          HasActiveMissionDeadline=lambda:self.urgent,
                          HasBleedingSquadmate=lambda _:False,ShouldEvacuate=lambda _:False,
                          ActionPointsAfterBlueMove=self.read_blue_points,
                          CanAttackWithActionPoints=lambda ability, _, points:
                              len(points) >= ability.GetMyTemplate().AbilityCosts[0].GetPointCost()),
                      Hazard=NS(NeedsPoisonEscape=lambda _:self.poison_escape),
                      TACTICALRULES=NS(GetGameRulesCache_Unit=self.read_weapon_cache),
                      Intel=NS(CanPlanAtTile=lambda _, tile: not self.world.IsTileOutOfRange(tile)),
                      Flank=NS(Damage=8, ReadEffectFlags=lambda effects, _:8 if effects else 0),
                      DefaultReservePoint="overwatch",
                      StandardActionsPerTurn=2, StandardActionPoint="standard",
                      eReturnType_Reference="reference", eStat_Mobility="eStat_Mobility",
                      eInvSlot_PrimaryWeapon="primary", INDEX_NONE=-1, METERSTOUNITS=lambda meters:meters,
                      X2WeaponTemplate=lambda item:item, X2AbilityToHitCalc_StandardAim=lambda aim:aim,
                      X2AbilityTarget_Single=lambda style:style, XComGameState_Ability=lambda ability:ability,
                      eTeam_XCom="XCom",InStr=lambda s,part,right=False:s.rfind(part) if right else s.find(part),
                      Len=len,Left=lambda value,count:value[:count],
                      Min=min,Max=max,FMin=min,FMax=max,Abs=abs,Square=lambda x:x*x,VSizeSq=lambda v:v.squared(),
                      Sqrt=sqrt,Vector=Vector,MakeStruct=NS,MakeScan=preparation_scan)
        for fixture in ("X2Effect_ReserveOverwatchPoints", "X2AbilityCost_ReserveActionPoints",
                        "X2AbilityCost_ActionPoints", "X2AbilityTrigger_EventListener"):
            self.env[fixture] = self.class_cast(fixture)
        for key, value in re.findall(r"^const (\w+) = (\d+);", SOURCE.read_text(encoding="utf-8-sig"), re.M):
            self.env[key] = int(value)
        self.helpers={}
        self.bind("NotePreparationTrace","TraceRank,TraceUnitID,TraceStage,TraceScore,Rank,UnitID,Stage,Score=0")
        self.bind("NotePreparationBudget","TraceRank,TraceUnitID,TraceStage,TraceScore,UnitID,ContactStatus,ContactReason")
        self.bind("DescribePreparationTrace","TraceRank,TraceUnitID,TraceStage,TraceScore")
        self.bind("IsContactOpeningEvidence","Evidence")
        self.bind("IsClearPreparationEvidence","Evidence,FirstBlue,EmergencyRoute")
        self.bind("MayPrepare","bAlreadyPrepared,bCombatThreats,bPatrolActive,bUrgent,bSnapshotComplete,MovePlanner,Evidence")
        self.bind("HasPersistentPoisonRow","Values,Status,Start,SourceID")
        self.bind("IsSharedPoisonCenter","Candidate,FirstMeters,SecondMeters,CasterMeters,RadiusMeters,ThrowMeters")
        self.bind("CanSharePoisonMidpoint","FirstMeters,SecondMeters,CasterMeters,bSameLevel,RadiusMeters,ThrowMeters")
        self.bind("ClosestPoisonDiskPoint","VictimMeters,PlaneCaster,RadiusMeters")
        self.bind("InteriorPoisonWitness","Candidate,Midpoint,LocalCaster,ThrowSquared,MidpointSquared")
        self.bind("CanSharePoisonFieldGeometry","FirstMeters,SecondMeters,CasterMeters,bSameLevel,RadiusMeters,ThrowMeters")
        self.bind("ScorePreparation","CurrentPairs,OpeningPairs,PreparedPairs,OrdinaryScore,OpeningScore,PreparedOpeningPairs=-1")
        self.bind("HasPreparationPointCost", "Template")
        self.bind("ReadPoisonApproachMeters", "Enemy,AbilityID,HistoryIndex")
        self.bind("CollectPoisonEnvelopes","Observer,HistoryIndex,Enemies,Envelopes,bReadApproach=False,IncompleteSources=None")
        self.bind("CollectOwnPositions","Observer,Positions")
        self.bind("SharesPoisonField","FirstTile,SecondTile,Envelopes,bApproachPairs=False")
        self.bind("CountPotentialPairs","Positions,Envelopes,MovingID,Destination,bApproachPairs=False")
        self.bind("MeasurePoisonCenter", "Center,Anchor,Points,Envelope,Best")
        self.bind("ProbePoisonCenter", "Center,Interior,Anchor,Points,Envelope,Best")
        self.bind("MeasurePoisonEnvelope", "Points,Envelope,Best")
        self.bind("PeakPoisonExposure", "Positions,Envelopes,MovingID,Destination")
        self.bind("CanPrepareWithBlue", "Opener,Preparer")
        self.bind("IsPreparationBlue", "Opener,Preparer,Path")
        self.bind("IsPreparationShot", "Template,Weapon,bReaction")
        self.bind("PreparationReservePoint", "ArmTemplate,Weapon")
        self.bind("MatchesPreparationReaction", "Template,Weapon,ReservePoint")
        self.bind("ReadReactionRef", "Soldier,AbilityID,WeaponID,Weapon,ReservePoint,Scan,Grant=''")
        self.bind("FindGrantedReaction", "Soldier,ReservePoint,WeaponID,Weapon,Grants,Scan")
        self.bind("FindPreparationReaction", "Soldier,ReservePoint,WeaponID,Weapon,ArmTemplate,Scan")
        self.bind("HasPreparationWeaponLane", "Soldier,Position,Shot,Weapon,Enemies,RemainingLOS")
        self.bind("DescribePreparationRead", "Detail,AbilityCount,ActionCount,LimitedOptions=0,bIncludeCounts=False")
        self.bind("DescribePreparationScan", "Detail,AbilityCount,ActionCount,Scan,LimitedOptions,LOSUsed")
        self.bind("IsPreparationInput", "Candidate")
        self.bind("CurrentPreparationRead", "History,HistoryIndex,Frame,Soldier,Primary")
        self.bind("FirstPreparationInput", "Candidate,Scan")
        self.bind("ReadPreparationInputs", "Soldier,Weapon,RemainingLOS,PointsAfterBlue,Cache,Scan=None,bStationary=False")
        self.bind("DescribePreparationOptions", "Options,LaneCandidates")
        self.bind("PreparationActionCost", "Soldier,Ability,PrimaryID,PointsAfterBlue")
        self.bind("ReadPreparationWeaponOptions", "Soldier,Destination,Enemies,RemainingLOS,Observation='',LaneCandidates=0,bStationary=False")
        self.bind("AppendPreparationPair", "Prior,StationaryID,MovingID,StationaryRead,MovingRead")
        self.bind("ShortPreparationOutcome", "RetryStage,OrdinaryScore,bCompared,bChosen,AlternateChoice,ComparisonReason")
        self.bind("DescribeShortPreparation", "Gate,EndpointsChecked")
        self.bind("PreservesPreparationAction", "Preparer,Destination,Alternate,AlternateDestination,Enemies,RemainingLOS,WeaponEvidence=''")
        self.bind("PreferAlternatePreparation", "Positions,Envelopes,PreparedPairs,IncompleteSources,"
                  "Preparer,Destination,Alternate,AlternateDestination,Enemies,RemainingLOS,Reason")
        self.bind("ComparePreparation","Opener,OpeningPath,OpeningScore,Preparer,PreparationPath,OrdinaryScore,"
                  "Enemies,HistoryIndex,Score,Reason,Alternate=None,AlternatePath=UCArray(),AlternateOrdinaryScore=0,"
                  "RemainingLOS=0,iUseAlternate=0,ShooterID=0,bApproachPairs=False",
                  (("return false;","return (false,Score,Reason,RemainingLOS,iUseAlternate);"),
                   ("return true;","return (true,Score,Reason,RemainingLOS,iUseAlternate);")))
        self.opening=UCArray([Tile(x) for x in (0,96,192,288,384,480)])
        self.preparation=UCArray([Tile(x) for x in (96,0,-96,-192,-288,-384,-480,-576)])
        self.caution="status=1 reason=revealed_native_geometry_los tile_allowance_left=32"
        self.clear="status=0 reason=clear_current_snapshot_only tile_allowance_left=32"

    @staticmethod
    def prepare_unit(unit):
        """Supply only current own AP/geometry and native metadata fixture APIs."""
        unit.UnitSize=1
        unit.GetMyTemplate.return_value.bCanTakeCover=False
        unit.IsFriendlyUnit=lambda other:unit.GetTeam()==other.GetTeam()
        unit.IsConcealed=lambda:False
        unit.IsMindControlled=lambda:False
        unit.UnitBreaksConcealment=lambda _:True
        unit.GetConcealmentDetectionDistance=lambda _:300
        unit.DoesUnitBreaksConcealmentIgnoringDistance=lambda:False
        unit.GetVisibilityRadius=lambda:300
        unit.NumActionPoints=lambda kind=None:2
        unit.NumActionPointsForMoving=lambda:2
        unit.ActionPoints=UCArray(["standard", "standard"])
        unit.IsAbleToAct=lambda:True
        unit.GetVisualizer=lambda:NS(GetMobility=lambda:10,
            m_kReachableTilesCache=NS(GetPathCostToTile=lambda tile:abs(tile-unit.TileLocation)/96))

    @staticmethod
    def class_cast(expected):
        """Use explicit mock class metadata for the supported stock properties."""
        return lambda obj: obj if getattr(obj, "Class", None) == expected else None

    @staticmethod
    def read_blue_points(soldier, output):
        """Supply the ordinary one-AP native blue spend on the existing fixture path."""
        output.extend(soldier.ActionPoints[:-1])
        return True

    def read_weapon_cache(self, ref, out):
        """Return the controlled native available actions for one owner."""
        actions = self.weapon_caches.get(ref.ObjectID)
        out.UnitObjectRef = ref
        out.LastUpdateHistoryIndex = self.history.index
        out.AvailableActions = UCArray(actions or [])
        return actions is not None

    def read_weapon_sight(self, start, target, out):
        """Record current default LOS for one tile pair without supplying future targets."""
        out.DefaultTargetDist = 400.0
        out.bVisibleFromDefault = start not in self.blocked_weapon_positions
        return target == self.enemy.TileLocation and out.bVisibleFromDefault

    def install_primary(self, unit, cost, reaction=False):
        """Install a renamed firearm action, plus a weapon-linked reaction if requested."""
        weapon = NS(iRange=-1, iTypicalActionCost=cost, OverwatchActionPoint="", Abilities=UCArray())
        item = NS(ObjectID=unit.ObjectID*100+10, GetMyTemplate=lambda:weapon, bRemoved=False,
                  OwnerStateObject=NS(ObjectID=unit.ObjectID))
        unit.GetItemInSlot = lambda _:item
        unit.GetReference = lambda:NS(ObjectID=unit.ObjectID)
        target = NS(Class="X2AbilityTarget_Single", OnlyIncludeTargetsInsideWeaponRange=True,
                    GetHitRange=lambda _:128.0)
        aim = NS(Class="X2AbilityToHitCalc_StandardAim", bMeleeAttack=False, bIndirectFire=False,
                 bMultiTargetOnly=False, bReactionFire=reaction)
        ap_cost = NS(Class="X2AbilityCost_ActionPoints", bMoveCost=False,
                     GetPointCost=lambda *_:weapon.iTypicalActionCost)
        shot = NS(AbilityTargetStyle=target, AbilityToHitCalc=aim, TargetingMethod=None,
                  AbilityMultiTargetStyle=None, AbilityTargetEffects=UCArray([NS()]),
                  AbilityCosts=UCArray([ap_cost]),
                  AbilityTriggers=UCArray())
        activation = shot
        unit.Abilities = UCArray()

        def find_ability(grant, source):
            """Model the SDK name and source filter without implementing the UC eligibility checks."""
            for ref in unit.Abilities:
                obj = self.history.objects.get(ref.ObjectID)
                if obj and obj.GetMyTemplateName() == grant and obj.SourceWeapon.ObjectID == source.ObjectID:
                    return ref
            return NS(ObjectID=0)

        unit.FindAbility = Mock(side_effect=find_ability)
        if reaction:
            shot.AbilityCosts = UCArray([NS(Class="X2AbilityCost_ReserveActionPoints", iNumPoints=1,
                                           AllowedTypes=UCArray(["overwatch"]))])
            shot.AbilityTriggers = UCArray([NS(Class="X2AbilityTrigger_EventListener",
                                               ListenerData=NS(EventID="ObjectMoved"))])
            activation = NS(AdditionalAbilities=UCArray(), AbilityTargetStyle=NS(Class="X2AbilityTarget_Self"), AbilityMultiTargetStyle=None,
                            AbilityCosts=UCArray([ap_cost]),
                            AbilityTargetEffects=UCArray([NS(Class="X2Effect_ReserveOverwatchPoints",
                                                             ReserveType="overwatch", NumPoints=1)]))
            self.install_weapon_action(unit, item, shot, offset=12)
        action = self.install_weapon_action(unit, item, activation, offset=11)
        self.weapon_caches[unit.ObjectID] = [NS(bInputTriggered=True, bFreeAim=False, AvailableCode="AA_Success",
                                               AbilityObjectRef=NS(ObjectID=action.ObjectID))]
        return weapon, activation, shot, action

    def install_weapon_action(self, unit, item, template, offset):
        """Install metadata on one owner and its equipped weapon, independent of names."""
        action = NS(ObjectID=unit.ObjectID*100+offset, bRemoved=False, OwnerStateObject=NS(ObjectID=unit.ObjectID),
                    SourceWeapon=NS(ObjectID=item.ObjectID), GetMyTemplate=lambda:template,
                    GetMyTemplateName=lambda:"RenamedWeaponAction")
        self.history.objects[action.ObjectID] = action
        unit.Abilities.AddItem(NS(ObjectID=action.ObjectID))
        return action

    def bind(self,name,args,replacements=()):
        """Bind real code, sharing the previously compiled helper dependencies."""
        body=function_body(SOURCE.read_text(encoding="utf-8-sig"),name)
        for old,new in replacements:
            self.assertIn(old,body)
            body=body.replace(old,new)
        self.helpers[name]=compile_actual(name,args,body,dict(self.env,**self.helpers))
        return self.helpers[name]

    def compare(self,score=33,opening_score=41,preparation=None,history_index=None):
        """Execute all actual comparison helpers and return the scalar result/evidence."""
        return self.helpers["ComparePreparation"](self.opener,self.opening,opening_score,
            self.preparer,self.preparation if preparation is None else preparation,score,self.refs,
            self.history.index if history_index is None else history_index,0,"")[:3]

    def weapon_preparation_proposals(self):
        """Use equal poison-pair reductions for two independently qualified native routes."""
        ally = UnitFixture(13, "RenamedAlly")
        self.prepare_unit(ally)
        ally.TileLocation = Tile(96)
        self.roster.append(ally)
        self.history.objects[ally.ObjectID] = ally
        self.opener.TileLocation = Tile(-840)
        self.preparer.TileLocation = Tile(0)
        paths = [[-840,-744], [0,-576], [96,672]]
        return [NS(unit=unit, found=True, path=UCArray(map(Tile,path)), score=score, routine=1, ticket=ticket,
                   evidence=evidence, deferred=UCArray(), deferred_score=0, deferred_evidence="")
                for unit,path,score,ticket,evidence in zip((self.opener,self.preparer,ally),paths,(41,34,32),
                                                          (0,1,1),(self.caution,self.clear,self.clear))]

    def test_primary_shot_shape_and_post_blue_budget(self):
        """Native AP costing reads the renamed weapon and its configured cost after one move."""
        weapon, _, shot, action = self.install_primary(self.preparer, cost=2)
        supports = self.helpers["IsPreparationShot"]
        options = self.helpers["ReadPreparationWeaponOptions"]
        endpoint = self.preparation[-1]
        self.assertTrue(supports(shot, weapon, False))
        self.assertFalse(supports(shot, weapon, True))
        self.assertEqual((1, 15, "lost", 1), options(self.preparer, endpoint, self.refs, 16))
        self.blocked_weapon_positions.add(self.preparer.TileLocation)
        self.assertEqual((0, 8, "lost_lane_unconfirmed", 1), options(self.preparer, endpoint, self.refs, 16))
        self.blocked_weapon_positions.clear()
        weapon.iTypicalActionCost = 1
        self.assertEqual((2, 15, "retained", 2), options(self.preparer, endpoint, self.refs, 16))
        action.OwnerStateObject.ObjectID = 999
        self.assertEqual((0, 16, "no_supported_option", 0), options(self.preparer, endpoint, self.refs, 16))

    def test_preparation_inputs_distinguish_each_missing_prerequisite(self):
        """Only the native action list is counted at the input gate."""
        read = self.helpers["ReadPreparationInputs"]
        unit = self.preparer
        weapon, _, _, _ = self.install_primary(unit, cost=1)
        rules = self.env["TACTICALRULES"]
        rules.GetGameRulesCache_Unit = Mock(wraps=self.read_weapon_cache)
        project = self.env["Mission"].ActionPointsAfterBlueMove

        def reason(template=weapon, budget=8):
            """Use fresh native out arguments for each read."""
            return read(unit, template, budget, UCArray(), NS())

        self.assertEqual("weapon_missing", reason(None))
        for invalid in (-2, 0):
            weapon.iRange = invalid
            self.assertEqual("range_unsupported", reason())
        weapon.iRange = -1
        self.env["TACTICALRULES"] = None
        without_rules = self.bind("ReadPreparationInputs", "Soldier,Weapon,RemainingLOS,PointsAfterBlue,Cache,Scan=None,bStationary=False")
        self.assertEqual("rules_missing", without_rules(unit, weapon, 8, UCArray(), NS()))
        unit.Abilities.Length = 65
        self.assertEqual("los_budget", reason(budget=0))
        self.env["Mission"].ActionPointsAfterBlueMove = lambda *_: False
        self.assertEqual("blue_cost_unconfirmed", reason())
        self.env["Mission"].ActionPointsAfterBlueMove = project
        unit.ActionPoints = UCArray(["standard"])
        self.assertEqual("no_ap_after_blue", reason())
        rules.GetGameRulesCache_Unit.assert_not_called()
        unit.ActionPoints.AddItem("standard")
        actions = self.weapon_caches.pop(unit.ObjectID)
        self.assertEqual("cache_unavailable", reason())
        self.weapon_caches[unit.ObjectID] = actions * 65
        self.assertEqual("action_limit.refs65.cache65.input65.ready65.check0.prefix0.find0.los0", reason())
        self.weapon_caches[unit.ObjectID].pop()
        points, cache = UCArray(), NS()
        self.assertEqual("", read(unit, weapon, 8, points, cache))
        self.assertEqual((["standard"], 64), (points, cache.AvailableActions.Length))
        self.assertEqual(3, rules.GetGameRulesCache_Unit.call_count)
        self.weapon_sight.assert_not_called()

    def test_preparation_action_cost_requires_usable_equipped_action(self):
        """Check ownership, weapon source and affordability on both sides of a blue move."""
        cost = self.helpers["PreparationActionCost"]
        unit = self.preparer
        weapon, _, _, action = self.install_primary(unit, cost=2)
        primary = action.SourceWeapon.ObjectID
        after = UCArray(["standard"])
        self.assertEqual(0, cost(unit, None, primary, after))
        self.assertEqual(0, cost(unit, action, primary + 1, after))
        self.assertEqual(0, cost(self.opener, action, primary, after))
        self.assertEqual(1, cost(unit, action, primary, after))
        weapon.iTypicalActionCost = 3
        self.assertEqual(0, cost(unit, action, primary, after))
        weapon.iTypicalActionCost = 1
        self.assertEqual(2, cost(unit, action, primary, after))
        action.bRemoved = True
        self.assertEqual(0, cost(unit, action, primary, after))

    def test_primary_shots_ignore_unrelated_ability_count(self):
        """A long reference list must not spend any additional history or LOS probes."""
        read = self.helpers["ReadPreparationWeaponOptions"]
        for cost, flag, label in ((1, 2, "retained"), (2, 1, "lost")):
            self.install_primary(self.preparer, cost)
            for count in (64, 65, 512):
                with self.subTest(cost=cost, count=count):
                    self.preparer.Abilities.Length = count
                    self.history.GetGameStateForObjectID.reset_mock()
                    suffix = f".refs{count}.cache1.input1.ready1.check1.prefix0.find0.los1" if count > 64 else ""
                    self.assertEqual((flag, 15, label + suffix, flag),
                                     read(self.preparer, self.preparation[-1], self.refs, 16))
                    # The two extra, constant reads verify the owner before and after the cache scan.
                    self.assertEqual(4, self.history.GetGameStateForObjectID.call_count)
                    self.preparer.FindAbility.assert_not_called()

    def test_e2e_same_equipped_reaction_at_64_and_65(self):
        """Swap only two references in a 65-entry list, preserving the real arming action and its cost."""
        proposals = self.weapon_preparation_proposals()
        opening, sniper, ally = proposals
        weapon, arm, _, _ = self.install_primary(sniper.unit, 2, reaction=True)
        self.install_primary(ally.unit, 1)
        reaction, ready = sniper.unit.Abilities
        weapon.Abilities = UCArray(["RenamedReaction"])
        arm.AdditionalAbilities = UCArray()
        self.history.objects[reaction.ObjectID].GetMyTemplateName = lambda: "RenamedReaction"
        refs = UCArray([ready] + [NS(ObjectID=8800 + n) for n in range(63)])
        refs.insert(63, reaction)
        sniper.unit.Abilities = refs
        for position in (64, 65):
            with self.subTest(position=position):
                self.assertIs(refs[position - 1], reaction)
                chosen, _ = self.controller([opening, ally, sniper])
                self.assertEqual(ally.unit.ObjectID, chosen[0].ObjectID)
                self.assertEqual(ally.path, chosen[1])
                self.assertIn("primary_action_preserved=true", chosen[4].casefold())
                self.assertEqual(1, len(self.weapon_caches[sniper.unit.ObjectID]))
                self.assertEqual(["standard", "standard"], sniper.unit.ActionPoints)
            refs[63], refs[64] = refs[64], refs[63]

    def test_reaction_scan_at_the_reference_boundary(self):
        """Without a grant link, keep the old prefix limit and explicit uncertainty."""
        self.install_primary(self.preparer, cost=2, reaction=True)
        reaction = self.preparer.Abilities[0]
        read = self.helpers["ReadPreparationWeaponOptions"]
        for index in (63, 64):
            with self.subTest(index=index):
                self.preparer.Abilities = UCArray([NS(ObjectID=8888)] * 65)
                self.preparer.Abilities[index] = reaction
                self.history.GetGameStateForObjectID.reset_mock()
                result = read(self.preparer, self.preparation[-1], self.refs, 16)
                if index == 63:
                    self.assertEqual((1, 15, "lost.refs65.cache1.input1.ready1.check1.prefix64.find0.los1", 1), result)
                    self.assertEqual(6, self.history.GetGameStateForObjectID.call_count)
                else:
                    self.assertEqual((-1, 16, "reaction_limit_lost.refs65.cache1.input1.ready1.check1.prefix64.find0.los0", 0), result)
                    self.assertEqual(4, self.history.GetGameStateForObjectID.call_count)
                self.assertEqual(1, sum(call.args[0] == 8888 for call in self.history.GetGameStateForObjectID.call_args_list))

    def test_reserve_and_listener_require_the_same_point(self):
        """Only a weapon-linked movement listener can consume the declared reserve."""
        weapon, arm, shot, action = self.install_primary(self.preparer, 1, reaction=True)
        point = self.helpers["PreparationReservePoint"]
        matches = self.helpers["MatchesPreparationReaction"]
        find = self.helpers["FindPreparationReaction"]
        self.assertEqual("", point(None, weapon))
        self.assertEqual("", point(shot, weapon))
        self.assertEqual("overwatch", point(arm, weapon))
        self.assertTrue(matches(shot, weapon, point(arm, weapon)))
        weapon.OverwatchActionPoint = "custom"
        self.assertEqual("custom", point(arm, weapon))
        self.assertFalse(matches(shot, weapon, point(arm, weapon)))
        shot.AbilityCosts[0].AllowedTypes[0] = "custom"
        self.assertTrue(matches(shot, weapon, "custom"))
        self.assertIsNone(find(self.preparer, "", action.SourceWeapon.ObjectID, weapon, arm, preparation_scan()))
        self.assertIsNone(find(self.preparer, "custom", action.SourceWeapon.ObjectID + 1, weapon, arm, preparation_scan()))
        arm.AbilityTargetEffects[0].NumPoints = 0
        self.assertEqual("", point(arm, weapon))
        shot.AbilityTriggers[0].ListenerData.EventID = "OtherEvent"
        self.assertFalse(matches(shot, weapon, "custom"))

    def test_long_read_diagnostics_distinguish_missing_roles_and_cache(self):
        """Do not label an unexamined reaction as missing or conflate the two counts."""
        describe = self.helpers["DescribePreparationRead"]
        self.assertEqual("lost", describe("lost", 64, 64))
        self.assertEqual("action_limit.refs48.cache65", describe("action_limit", 48, 65))
        for flag, role in ((1, "lost"), (2, "retained"), (3, "both")):
            label = f"reaction_limit_{role}.refs91.cache48"
            self.assertEqual(label, describe("no_supported_option", 91, 48, flag))
            self.assertEqual("retained." + label, describe("retained", 91, 48, flag))

    def test_unknown_stationary_reaction_cannot_authorize_partner_movement(self):
        """Keep a mobile shot but veto the mover if its other reserve might require standing."""
        self.short_search_reader(self.preparation, [])
        unit = self.preparer
        _, arm, _, _ = self.install_primary(unit, cost=2, reaction=True)
        item = unit.GetItemInSlot("primary")
        # A second native action spends only one AP on this same weapon.
        _, _, direct, _ = self.install_primary(self.opener, cost=1)
        extra = self.install_weapon_action(unit, item, direct, offset=13)
        self.install_primary(self.opener, cost=2)
        cache = self.weapon_caches[unit.ObjectID]
        cache.append(NS(bInputTriggered=True, bFreeAim=False, AvailableCode="AA_NoTargets",
                        AbilityObjectRef=NS(ObjectID=extra.ObjectID)))
        unit.Abilities = UCArray([NS(ObjectID=8888)] * 62 + [unit.Abilities[1], unit.Abilities[2], unit.Abilities[0]])
        read = self.helpers["ReadPreparationWeaponOptions"]
        pair = self.helpers["CollectShortPreparationPairs"]
        positions = UCArray(NS(UnitID=u.ObjectID, Tile=u.TileLocation) for u in (self.opener, unit))
        envelopes = [NS(CasterMeters=Vector(0), RadiusMeters=4, ThrowMeters=20)]
        for order in range(2):
            with self.subTest(order=order):
                result = read(unit, unit.TileLocation, self.refs, 16)
                self.assertEqual((6, 15, "retained.reaction_limit_lost.refs65.cache2.input2.ready1.check2.prefix64.find0.los1", 2), result)
                self.assertFalse(self.helpers["PreservesPreparationAction"](
                    self.opener, self.opener.TileLocation, unit, unit.TileLocation, self.refs, 16)[0])
                selection = pair(self.opener, self.opener.TileLocation, positions, envelopes,
                                 self.refs, 64, UCArray(), UCArray(), "", "")
                self.assertFalse(selection[0])
                self.assertEqual("weapon_options_unconfirmed", selection[-2])
                cache.reverse()
        arm.AbilityCosts[0].GetPointCost = lambda: 1
        self.assertEqual((2, 15, "retained.reaction_limit_retained.refs65.cache2.input2.ready1.check2.prefix64.find0.los1", 2),
                         read(unit, unit.TileLocation, self.refs, 16))

    def test_e2e_long_reference_lists_reach_pair_and_verified_endpoint(self):
        """Drive the short route through the controller with two full weapon lists."""
        proposals, _, remaining, observation, path = self.short_preparation_scan(True, 45, include_short=False)
        shooter = proposals[-1].unit
        for proposal in proposals:
            proposal.unit.GetItemInSlot = lambda _: None
        self.install_primary(shooter, 2)
        self.install_primary(self.preparer, 1)
        shooter.Abilities.Length = 85
        self.preparer.Abilities.Length = 72
        find, cache = self.short_search_reader(path, [Tile(-288), path[-1]])
        finish, _, _ = self.finish_budget_reader()
        chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                                    run_rejected=False, budget_observation=observation, short_search=find)
        evidence = self.chosen_record(chosen, remaining)[0]
        self.assertEqual((self.preparer, path, 45, False), chosen[:4])
        detail = ".input1.ready1.check1.prefix0.find0.los1"
        self.assertIn(f"s13.lost.refs85.cache1{detail}/m12.retained.refs72.cache1{detail}", evidence)
        self.assertIn(f"short_weapon_endpoint=m12.retained.refs72.cache1{detail}", evidence)
        self.assertEqual(["standard", "standard"], shooter.ActionPoints)
        cache.BuildPathToTile.assert_called_once()
        finish.assert_called_once()

    def test_weapon_observations_distinguish_actions_from_geometric_proof(self):
        """Cover every subset of confirmed lines for both action costs."""
        describe = self.helpers["DescribePreparationOptions"]
        for candidates, outcomes in (
                (0, {0: "no_supported_option"}),
                (1, {0: "lost_lane_unconfirmed", 1: "lost"}),
                (2, {0: "lane_unconfirmed", 2: "retained"}),
                (3, {0: "both_lanes_unconfirmed", 1: "lost_retained_unclear",
                     2: "retained_lost_unclear", 3: "lost_and_retained"})):
            for confirmed, expected in outcomes.items():
                with self.subTest(candidates=candidates, confirmed=confirmed):
                    self.assertEqual(expected, describe(confirmed, candidates))

    def test_cache_failure_empty_cache_and_last_probe_are_distinct(self):
        """Clear stale out values and fail closed even when the last LOS probe sees a line."""
        options = self.helpers["ReadPreparationWeaponOptions"]
        unit = self.preparer
        self.install_primary(unit, cost=1)
        args = (unit, self.preparation[-1], self.refs)
        self.assertEqual((-1, 0, "los_budget", 2), options(*args, 1))
        self.weapon_caches[unit.ObjectID] = []
        self.assertEqual((0, 3, "no_supported_option", 0), options(*args, 3, "stale", 3))
        del self.weapon_caches[unit.ObjectID]
        self.assertEqual((-1, 3, "cache_unavailable", 0), options(*args, 3, "stale", 3))
        self.assertEqual(1, self.weapon_sight.call_count)

    def test_pair_trace_marks_omissions_and_keeps_final_roles(self):
        """A saturated trace never hides the final check or cuts through a pair."""
        append = self.helpers["AppendPreparationPair"]
        first = append("", 13, 11, "lost", "cache_unavailable")
        self.assertEqual("s13.lost/m11.cache_unavailable", first)
        trace = first
        for partner in range(20, 120):
            trace = append(trace, 13, partner, "lost", "blue_cost_unconfirmed")
        trace = append(trace, 13, 12, "lost", "retained")
        self.assertTrue(trace.startswith(first + ","))
        self.assertTrue(trace.endswith(",...,s13.lost/m12.retained"))
        self.assertEqual(1, trace.count("..."))
        self.assertLess(len(trace), 300)
        for entry in trace.split(","):
            self.assertRegex(entry, r"^(?:[.]{3}|s13[.]lost/m[0-9]+[.][a-z_]+)$")

    def test_native_movement_reaction_matches_reserve_and_source(self):
        """Match a renamed arm/shot pair from the reserve type and ObjectMoved listener."""
        weapon, arm, shot, action = self.install_primary(self.preparer, cost=2, reaction=True)
        read = self.helpers["FindPreparationReaction"]
        reserve = self.helpers["PreparationReservePoint"](arm, weapon)
        expected = read(self.preparer, reserve, action.SourceWeapon.ObjectID, weapon, arm, preparation_scan())
        self.assertIs(shot, expected.GetMyTemplate())
        options = self.helpers["ReadPreparationWeaponOptions"]
        self.assertEqual((1, 15, "lost.refs2.cache1.input1.ready1.check1.prefix1.find0.los1", 1),
                         options(self.preparer, self.preparation[-1], self.refs, 16))
        shot.AbilityTriggers[0].ListenerData.EventID = "OtherEvent"
        self.assertIsNone(read(self.preparer, reserve, action.SourceWeapon.ObjectID, weapon, arm, preparation_scan()))
        self.assertEqual((-1, 16, "no_supported_option.reaction_unverified.refs2.cache1.input1.ready1.check1.prefix2.find0.los0", 0),
                         options(self.preparer, self.preparation[-1], self.refs, 16))
        shot.AbilityTriggers[0].ListenerData.EventID = "ObjectMoved"
        shot.AbilityCosts[0].AllowedTypes[0] = "different_reserve"
        self.assertIsNone(read(self.preparer, reserve, action.SourceWeapon.ObjectID, weapon, arm, preparation_scan()))

    def test_primary_action_rejects_multiple_point_costs_and_unknown_components(self):
        """The nominal AP comparison accepts one ordinary point-cost component."""
        _, template, _, _ = self.install_primary(self.preparer, cost=2)
        check = self.helpers["HasPreparationPointCost"]
        self.assertTrue(check(template))
        template.AbilityCosts.AddItem(NS(Class="X2AbilityCost_Ammo"))
        self.assertTrue(check(template))
        template.AbilityCosts[1] = template.AbilityCosts[0]
        self.assertFalse(check(template))
        template.AbilityCosts[1] = NS(Class="ModSpecialCost")
        self.assertFalse(check(template))

    def test_weapon_lane_requires_default_visibility_range_and_budget(self):
        """Treat blocked or out-of-range tile pairs as unavailable geometric evidence."""
        weapon, _, shot, action = self.install_primary(self.preparer, cost=1)
        weapon.iRange = 1
        args = (self.preparer, self.preparation[-1], action, weapon, self.refs)
        lane = self.helpers["HasPreparationWeaponLane"]
        self.assertEqual((True, 15), lane(*args, 16))
        shot.AbilityTargetStyle.GetHitRange = lambda _:10.0
        self.assertEqual((False, 8), lane(*args, 16))
        self.assertEqual((False, 0), lane(*args, 0))

    def test_e2e_preserve_action_with_two_equally_safe_routes(self):
        """Two verified routes preserve the higher-cost stationary action and dispatch the ally's path."""
        proposals = self.weapon_preparation_proposals()
        _, sniper, ally = proposals
        weapon, *_ = self.install_primary(sniper.unit, 2, reaction=True)
        self.install_primary(ally.unit, 1)
        accepted, rejected = self.controller([proposals[0], ally, sniper])
        self.assertIs(ally.unit, accepted[0])
        self.assertEqual(ally.path, accepted[1])
        self.assertEqual(45, accepted[2])
        self.assertIn("status=0 reason=clear_current_snapshot_only", accepted[4])
        self.assertIn("primary_action_preserved=true", accepted[4].casefold())
        self.assertTrue(accepted[5])
        self.assertFalse(rejected[5])

        # A weapon mod that makes the arming affordable after blue removes the preference.
        weapon.iTypicalActionCost = 1
        self.assertIs(sniper.unit, self.controller(proposals)[0][0])
        weapon.iTypicalActionCost = 2
        self.blocked_weapon_positions.add(ally.path[-1])
        self.assertIs(sniper.unit, self.controller(proposals)[0][0])
        self.blocked_weapon_positions.clear()
        self.assertIs(sniper.unit, self.controller(proposals[:2])[0][0])
        self.assertIs(sniper.unit, self.controller(proposals, budget_remaining=[1024,128,0,64])[0][0])
        ally.path[-1] = Tile(288)
        self.assertIs(sniper.unit, self.controller(proposals)[0][0])
        self.assertIs(proposals[0].unit, self.controller(proposals, threats=True)[0][0])
        self.poison_escape = True
        self.assertIs(proposals[0].unit, self.controller(proposals)[0][0])

    def test_exact_contact_and_scope(self):
        """Only actual Caution opener and existing first-blue Clear qualify."""
        opening=self.helpers["IsContactOpeningEvidence"]
        clear=self.helpers["IsClearPreparationEvidence"]
        scope=self.helpers["MayPrepare"]
        self.assertTrue(opening(self.caution))
        self.assertTrue(opening("status=1 reason=moving_soldier_detection pairs_left=1"))
        for evidence in ("",self.clear,"status=-1 reason=decision_budget pairs_left=1",
                         "status=1 reason=destructive_traversal pairs_left=1",
                         "status=1 reason=revealed_native_geometry_los_fake pairs_left=1"):
            self.assertFalse(opening(evidence))
        self.assertTrue(clear(self.clear,1,0))
        for args in ((self.caution,1,0),(self.clear,0,0),(self.clear,1,1)):
            self.assertFalse(clear(*args))
        self.assertTrue(scope(False,False,False,False,True,"mission",self.caution))
        for args in ((True,False,False,False,True),(False,True,False,False,True),
                     (False,False,True,False,True),(False,False,False,True,True),
                     (False,False,False,False,False)):
            self.assertFalse(scope(*args,"mission",self.caution))
        self.assertFalse(scope(False,False,False,False,True,"contact_search",self.caution))

    def test_installed_row_contract_uses_known_values_and_source(self):
        """Read actual equipped ability; names do not supply a field or its range."""
        ok,rows=self.facts.read()
        self.assertTrue(ok)
        _,values,status=rows[0]
        qualify=self.helpers["HasPersistentPoisonRow"]
        self.assertTrue(qualify(UCArray(values),UCArray(status),0,201))
        for name in ("PoisonSource","PoisonWorldEffect","PoisonCylinder","PoisonGroundOnly",
                     "PoisonThrowMeters","PoisonRadiusMeters","PoisonHeightMeters","PoisonFieldTurns"):
            i=self.facts.uc[name]
            bad=UCArray(status)
            bad[i]=0
            self.assertFalse(qualify(UCArray(values),bad,0,201),name)
            if name!="PoisonSource":
                bad_values=UCArray(values)
                bad_values[i]=0
                self.assertFalse(qualify(bad_values,UCArray(status),0,201),name)
        self.assertFalse(qualify(UCArray(values),UCArray(status),0,0))
        self.assertFalse(qualify(UCArray(values),UCArray(status[:-1]),0,201))
        self.assertFalse(qualify(UCArray(values),UCArray(status),1,201))
        self.assertFalse(qualify(UCArray(values),UCArray(status),-1,201))
        values[3]=float("nan")
        self.assertFalse(qualify(UCArray(values),UCArray(status),0,201))

    def test_midpoint_metric_and_pair_deduplication(self):
        """A pair on one level, within diameter and nominal throw; duplicate fields count once."""
        inside=self.helpers["CanSharePoisonMidpoint"]
        self.assertTrue(inside(Vector(0),Vector(8),Vector(22),True,4,18))
        self.assertFalse(inside(Vector(0),Vector(8.01),Vector(22),True,4,18))
        self.assertFalse(inside(Vector(0),Vector(8),Vector(22.01),True,4,18))
        self.assertFalse(inside(Vector(0),Vector(1),Vector(0),False,4,18))
        self.assertFalse(inside(Vector(0),Vector(1),Vector(0),True,0,18))
        self.assertFalse(inside(Vector(0),Vector(1),Vector(0),True,4,0))
        envs=UCArray()
        self.assertTrue(self.helpers["CollectPoisonEnvelopes"](self.opener,self.history.index,self.refs,envs))
        self.assertEqual(1,len(envs))
        self.assertEqual((18,4,Vector(10)),(envs[0].ThrowMeters,envs[0].RadiusMeters,envs[0].CasterMeters))
        positions=UCArray()
        self.assertTrue(self.helpers["CollectOwnPositions"](self.opener,positions))
        self.assertEqual([11,12],[p.UnitID for p in positions])
        count=self.helpers["CountPotentialPairs"]
        self.assertEqual(1,count(positions,UCArray(envs*2),0,Tile(0)))
        self.assertEqual(1,count(positions,envs,11,Tile(480)))
        self.assertEqual(0,count(positions,envs,12,Tile(-576)))
        self.assertEqual([0,96],[p.Tile for p in positions])

    @staticmethod
    def poison_action_cost(points=1, **overrides):
        """Supply only the installed nominal cost properties used by the forecast."""
        properties = dict(Class="X2AbilityCost_ActionPoints", iNumPoints=points,
                          bMoveCost=False, bAddWeaponTypicalCost=False, AllowedTypes=UCArray(["standard"]))
        return NS(**(properties | overrides))

    def test_move_estimate_requires_supported_installed_standard_cast(self):
        """Read only mobility when the cost fits after one standard move."""
        read = self.helpers["ReadPoisonApproachMeters"]
        ability = self.history.objects[101]
        template = ability.GetMyTemplate.return_value
        for cost, expected in (
                (self.poison_action_cost(), 12), (self.poison_action_cost(2), 0),
                (self.poison_action_cost(0), 0), (self.poison_action_cost(bMoveCost=True), 0),
                (self.poison_action_cost(bAddWeaponTypicalCost=True), 0),
                (self.poison_action_cost(AllowedTypes=UCArray(["special"])), 0),
                (self.poison_action_cost(Class="ModdedAPCost"), 0)):
            with self.subTest(cost=cost):
                self.enemy.GetCurrentStat.reset_mock()
                template.AbilityCosts = UCArray([cost])
                self.assertEqual(expected, read(self.enemy, 101, self.history.index))
                if expected:
                    self.enemy.GetCurrentStat.assert_called_once_with("eStat_Mobility")
                else:
                    self.enemy.GetCurrentStat.assert_not_called()
        template.AbilityCosts = UCArray([self.poison_action_cost()])
        self.enemy.stats["eStat_Mobility"] = -1
        self.assertEqual(0, read(self.enemy, 101, self.history.index))
        ability.bRemoved = True
        self.assertEqual(0, read(self.enemy, 101, self.history.index))
        self.assertEqual(0, read(self.enemy, 999, self.history.index))

    def test_shared_poison_center_checks_all_three_bounds(self):
        """A witness must fit both footprints, plane and 3D throw range."""
        check = self.helpers["IsSharedPoisonCenter"]
        first, second, caster = Vector(-3), Vector(3), Vector(0,10)
        self.assertTrue(check(Vector(0,4), first, second, caster, 5, 6))
        self.assertFalse(check(Vector(0,4.01), first, second, caster, 5, 6))
        self.assertFalse(check(Vector(0,4), first, second, caster, 5, 5.99))
        self.assertFalse(check(Vector(0,4,1), first, second, caster, 5, 6))
        self.assertFalse(check(first, first, second, caster, 5, 20))
        self.assertFalse(check(second, first, second, caster, 5, 20))

    def test_closest_poison_disk_point(self):
        """Project onto a closed disk without dividing at zero or altering the input."""
        project = self.helpers["ClosestPoisonDiskPoint"]
        victim = Vector(0,0,2)
        self.assertEqual(victim, project(victim, victim, 5))
        inside = Vector(2,1,2)
        self.assertEqual(inside, project(victim, inside, 5))
        self.assertEqual(Vector(3,4,2), project(victim, Vector(6,8,2), 5))
        self.assertEqual(Vector(0,0,2), victim)

    def test_shared_poison_field_geometry_witnesses_and_rejections(self):
        """Cover projections, both chord ends, elevation, tangency and infeasible lenses."""
        share = self.helpers["CanSharePoisonFieldGeometry"]
        midpoint = self.helpers["CanSharePoisonMidpoint"]
        for first, second, caster, radius, throw in (
                (Vector(0), Vector(2), Vector(20), 4, 18),
                (Vector(-3), Vector(3), Vector(0,10), 5, 7),
                (Vector(-3), Vector(3), Vector(0,-10), 5, 7),
                (Vector(-3,0,2), Vector(3,0,2), Vector(1,0,5), 5, 3),
                (Vector(0), Vector(0), Vector(5), 4, 1)):
            with self.subTest(first=first,second=second,caster=caster):
                self.assertFalse(midpoint(first, second, caster, True, radius, throw))
                self.assertTrue(share(first, second, caster, True, radius, throw))
                self.assertTrue(share(second, first, caster, True, radius, throw))
        self.assertTrue(share(Vector(0), Vector(8), Vector(22), True, 4, 18))
        for first, second, caster, same, radius, throw in (
                (Vector(0), Vector(8.01), Vector(22), True, 4, 18),
                (Vector(0), Vector(2), Vector(22.01), True, 4, 18),
                # Both separate disks reach range; the intersection does not.
                (Vector(-3), Vector(3), Vector(0,10), True, 5, 5.8),
                (Vector(0), Vector(0), Vector(5), True, 4, 0.9),
                (Vector(0), Vector(2,0,1), Vector(0), True, 4, 18),
                (Vector(0), Vector(2), Vector(0,0,19), True, 4, 18),
                (Vector(0), Vector(1), Vector(0), False, 4, 18),
                (Vector(0), Vector(1), Vector(0), True, 0, 18),
                (Vector(0), Vector(1), Vector(0), True, 4, 0)):
            with self.subTest(first=first,second=second,caster=caster):
                self.assertFalse(share(first, second, caster, same, radius, throw))

    def test_interior_poison_witness_spends_only_available_throw_slack(self):
        """Keep exact tangencies; otherwise move inward without extending throw."""
        inward = self.helpers["InteriorPoisonWitness"]
        check = self.helpers["IsSharedPoisonCenter"]
        first, second = Vector(-3), Vector(3)
        midpoint, candidate, caster = Vector(0), Vector(0,4), Vector(0,10)
        # Distances squared to caster are 36 at candidate, 100 at midpoint.
        self.assertEqual(candidate, inward(candidate,midpoint,caster,36,100))
        self.assertEqual(candidate, inward(candidate,midpoint,caster,35,100))
        witness = inward(candidate,midpoint,caster,49,100)
        self.assertGreater(witness.Y,0)
        self.assertLess(witness.Y,4)
        self.assertTrue(check(witness,first,second,caster,5,7))
        self.assertEqual(Vector(0,2), inward(candidate,midpoint,caster,121,100))
        self.assertEqual(midpoint, inward(midpoint,midpoint,caster,121,100))

    def test_shared_poison_geometry_is_translation_invariant(self):
        """#293 review: the same strict interior witness works in both map frames."""
        source = SOURCE.read_text(encoding="utf-8-sig")
        for vector,scalar in ((Vector,float),(Float32Vector,float32)):
            # Bind the actual UC functions again with the selected arithmetic.
            # Scalar expression evaluation remains Python; this is a rounded
            # vector/square/sqrt adapter, not an UnrealScript VM emulator.
            env = dict(self.env, Vector=vector, Square=lambda v:scalar(v*v),
                       Sqrt=lambda v:scalar(sqrt(v)))
            for name,args in (
                    ("IsSharedPoisonCenter","Candidate,FirstMeters,SecondMeters,CasterMeters,RadiusMeters,ThrowMeters"),
                    ("ClosestPoisonDiskPoint","VictimMeters,PlaneCaster,RadiusMeters"),
                    ("InteriorPoisonWitness","Candidate,Midpoint,LocalCaster,ThrowSquared,MidpointSquared"),
                    ("CanSharePoisonFieldGeometry","FirstMeters,SecondMeters,CasterMeters,bSameLevel,RadiusMeters,ThrowMeters")):
                env[name] = compile_actual(name,args,function_body(source,name),env)
            share,check = env["CanSharePoisonFieldGeometry"],env["IsSharedPoisonCenter"]
            for shift in (vector(0,0), vector(30,45), vector(-150,90,12)):
                first = vector(30,46.5) - shift
                second = vector(33,45) - shift
                caster = vector(22.5,30) - shift
                witness = vector(30,45) - shift
                self.assertTrue(check(witness, first, second, caster, 4, 18))
                for a,b in ((first,second),(second,first)):
                    with self.subTest(precision=vector.__name__,shift=shift,first=a):
                        self.assertTrue(share(a,b,caster,True,4,18))
                        self.assertFalse(share(a,b,caster,True,4,12))
                # Preserve closed tangency, then reject a just-outside throw
                # and a just-disconnected pair, without any distance epsilon.
                a,b,c = vector(0)-shift,vector(2)-shift,vector(22)-shift
                self.assertTrue(share(a,b,c,True,4,18))
                self.assertFalse(share(a,b,c,True,4,17.999))
                self.assertFalse(share(a,vector(8.001)-shift,c,True,4,18))

    def test_shared_poison_geometry_preserves_six_witness_budget(self):
        """The worst-case miss does not add center checks or native queries."""
        source = SOURCE.read_text(encoding="utf-8-sig")
        check = Mock(wraps=self.helpers["IsSharedPoisonCenter"])
        share = compile_actual("CanSharePoisonFieldGeometry",
            "FirstMeters,SecondMeters,CasterMeters,bSameLevel,RadiusMeters,ThrowMeters",
            function_body(source,"CanSharePoisonFieldGeometry"),
            dict(self.env, **{**self.helpers,"IsSharedPoisonCenter":check}))
        self.assertFalse(share(Vector(-3),Vector(3),Vector(0,10),True,5,5.8))
        self.assertEqual(6,check.call_count)
        check.reset_mock()
        self.assertFalse(share(Vector(0),Vector(11),Vector(0,10),True,5,18))
        check.assert_not_called()

    def test_translated_poison_lens_reaches_actual_pair_counter(self):
        """The review geometry is used consistently for current and projected counts."""
        count = self.helpers["CountPotentialPairs"]
        # Tiles are synthetic integral grid coordinates; the world fixture
        # supplies metric positions after the existing world-unit conversion.
        first = NS(X=20,Y=31,Z=0)
        second = NS(X=22,Y=30,Z=0)
        safe = NS(X=26,Y=30,Z=0)
        positions = UCArray([NS(UnitID=11,Tile=first),NS(UnitID=12,Tile=second)])
        for shift in (Vector(0),Vector(30,45),Vector(-150,90,12)):
            self.world.GetPositionFromTileCoordinates = lambda tile: (Vector(tile.X*1.5,tile.Y*1.5,tile.Z) - shift)*64
            caster = Vector(22.5,30)-shift
            envelopes = UCArray([NS(CasterMeters=caster,RadiusMeters=4,ThrowMeters=18)])
            self.assertEqual(1,count(positions,envelopes,0,first))
            self.assertEqual(1,count(positions,UCArray(envelopes*2),0,first))
            self.assertEqual(0,count(positions,envelopes,12,safe))
            self.assertEqual([first,second],[p.Tile for p in positions])

    def test_off_midpoint_pair_count_uses_one_consistent_geometry(self):
        """Actual metadata and current/projected pair counts agree on the new witness."""
        self.opener.TileLocation = Tile(-192)
        self.preparer.TileLocation = Tile(-96)
        self.enemy.TileLocation = Tile(1152)
        envelopes, positions = UCArray(), UCArray()
        self.assertTrue(self.helpers["CollectPoisonEnvelopes"](
            self.opener, self.history.index, self.refs, envelopes))
        self.assertTrue(self.helpers["CollectOwnPositions"](self.opener, positions))
        envelope = envelopes[0]
        self.assertEqual((18,4,Vector(18)), (envelope.ThrowMeters,envelope.RadiusMeters,envelope.CasterMeters))
        old = self.helpers["CanSharePoisonMidpoint"]
        self.assertFalse(old(Vector(-3),Vector(-1.5),envelope.CasterMeters,True,4,18))
        share = self.helpers["SharesPoisonField"]
        self.assertTrue(share(self.opener.TileLocation,self.preparer.TileLocation,envelopes))
        count = self.helpers["CountPotentialPairs"]
        self.assertEqual(1,count(positions,UCArray(envelopes*2),0,Tile(0)))
        self.assertEqual(1,count(positions,envelopes,self.opener.ObjectID,Tile(-96)))
        self.assertEqual(0,count(positions,envelopes,self.opener.ObjectID,Tile(-672)))
        self.assertEqual([Tile(-192),Tile(-96)],[position.Tile for position in positions])
        self.assertEqual(0,count(positions,UCArray(),0,Tile(0)))
        self.facts.weapon.iRange = 1
        self.assertTrue(self.helpers["CollectPoisonEnvelopes"](
            self.opener,self.history.index,self.refs,envelopes))
        self.assertFalse(share(self.opener.TileLocation,self.preparer.TileLocation,envelopes))

    def test_bounded_roster_and_installed_snapshot(self):
        """Oversized roster or invalid source cannot certify an alternative."""
        collect=self.helpers["CollectPoisonEnvelopes"]
        envs=UCArray()
        self.assertFalse(collect(self.opener,self.history.index,UCArray(self.refs*3),envs))
        self.assertEqual(0,self.read_fields.call_count)
        self.assertFalse(collect(self.opener,self.history.index+1,self.refs,envs))
        self.assertEqual(0,self.read_fields.call_count)
        self.facts.item.OwnerStateObject.ObjectID=999
        self.assertFalse(collect(self.opener,self.history.index,self.refs,envs))
        self.assertEqual([],envs)
        self.facts.item.OwnerStateObject.ObjectID=21
        self.assertTrue(collect(self.opener,self.history.index,self.refs,envs))
        self.assertEqual(1,len(envs))
        positions=UCArray()
        self.preparer.UnitSize=2
        self.assertFalse(self.helpers["CollectOwnPositions"](self.opener,positions))
        self.preparer.UnitSize=1
        for n in range(11):
            unit=UnitFixture(1000+n,"Own")
            unit.TileLocation=Tile(0)
            self.prepare_unit(unit)
            self.roster.append(unit)
        self.assertFalse(self.helpers["CollectOwnPositions"](self.opener,positions))

    def test_score_requires_reduction_and_competition(self):
        """A modest bounded bonus cannot bypass existing native value or a tie."""
        score=self.helpers["ScorePreparation"]
        self.assertEqual(46,score(1,1,0,33,41))
        self.assertEqual(55,score(4,3,0,33,41))
        self.assertEqual(46,score(3,1,1,33,41,0))
        self.assertEqual(46,score(2,3,1,33,41,0))
        for args in ((1,1,1,33,41),(0,1,0,33,41),(1,0,0,33,41),
                     (1,1,-1,33,41),(1,1,0,2,41),(1,1,0,33,46),
                     (1,1,0,33,200),(3,1,1,33,41,1),(3,1,1,33,41,2),(3,1,3,33,41,0)):
            self.assertEqual(-10000,score(*args))

    def test_compare_actual_reader_and_current_native_blue(self):
        """Exercise actual full comparison and preserve the ordinary opener on failure."""
        ok,score,reason=self.compare()
        self.assertTrue(ok)
        self.assertEqual(46,score)
        self.assertIn("pairs_current=1 pairs_opening=1 pairs_prepared=0 envelopes=1",reason)
        self.assertEqual(0,self.opener.TileLocation)
        self.assertEqual(96,self.preparer.TileLocation)
        self.facts.weapon.iRadius=5
        self.assertFalse(self.compare()[0]) # 9m separation still inside changed 10m diameter
        self.facts.weapon.iRadius=4
        self.facts.weapon.iRange=2
        self.assertFalse(self.compare()[0]) # current pair outside nominal throw
        self.facts.weapon.iRange=12
        self.facts.uc["PoisonFieldDuration"]=0
        self.assertIn("no_confirmed_persistent_poison",self.compare()[2])
        self.facts.uc["PoisonFieldDuration"]=2
        self.assertFalse(self.compare(opening_score=80)[0])
        self.assertFalse(self.compare(history_index=self.history.index+1)[0])
        self.assertFalse(self.compare(preparation=UCArray([Tile(0),Tile(-576)]))[0])
        self.preparer.NumActionPoints=lambda kind=None:1
        self.assertEqual("native_blue_unavailable",self.compare()[2])
        self.preparer.NumActionPoints=lambda kind=None:2
        self.preparer.NumActionPointsForMoving=lambda:1
        self.assertFalse(self.compare()[0])
        self.preparer.NumActionPointsForMoving=lambda:2
        self.legal_move=False
        self.assertFalse(self.compare()[0])
        self.legal_move=True
        self.poison_escape=True
        self.assertFalse(self.compare()[0])
        self.poison_escape=False
        self.preparer.GetVisualizer=lambda:NS(GetMobility=lambda:5,
            m_kReachableTilesCache=NS(GetPathCostToTile=lambda _:7))
        self.assertFalse(self.compare()[0])

    def proposals(self):
        """Run real prefix/local route gates and contact assessor on the same positions."""
        remaining=[1024,128,512]
        records=[]
        proposals=[]
        for unit,prefix,candidates,gain,cohesion in (
            (self.opener,self.opening[:-1],[self.opening],45,0),
            (self.preparer,self.preparation,[],12,8)):
            evidence,deferred=[],[]
            found,path,score,routine,ticket=self.route.choose_route(
                unit,prefix,candidates,remaining,records,local_gain=gain,
                cohesion_gain=cohesion,evidence=evidence,deferred=deferred)
            proposals.append(NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                evidence=evidence[0],deferred=deferred[0],deferred_score=deferred[1],
                deferred_evidence=evidence[1]))
        self.assertEqual((True,41,0),(proposals[0].found,proposals[0].score,proposals[0].ticket))
        self.assertEqual((True,33,1),(proposals[1].found,proposals[1].score,proposals[1].ticket))
        self.assertTrue(self.helpers["IsContactOpeningEvidence"](proposals[0].evidence))
        self.assertTrue(self.helpers["IsClearPreparationEvidence"](proposals[1].evidence,1,0))
        return proposals,remaining,records

    def controller(self,proposals,visited=(),already=False,ready=False,patrol=False,threats=False,
                   trace_enabled=True,endpoint_reads=None,reject_final=False,
                   finish_budget=None,budget_remaining=None,priority_veto=False,run_rejected=True,
                   budget_observation="",capture_markers=None,short_search=None):
        """Execute the actual retention, ordinary comparison, final prep and accept guard."""
        source=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        make=decision_flow(source)
        squad_loop = make.index("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', UnitState)")
        fields = r"PreContact(?:Unit|Path\.Length|Score|Evidence)|AlternatePreContactUnit|BudgetPreparationUnit"
        initializers = re.findall(r"(?m)^\s*((?:" + fields + r") = [^;\n]+;)", make[:squad_loop])
        self.assertCountEqual(initializers, ["PreContactUnit = none;", "PreContactPath.Length = 0;",
                              "PreContactScore = 0.0;", 'PreContactEvidence = "";',
                              "AlternatePreContactUnit = none;", "BudgetPreparationUnit = none;"])
        start=make.index('if (bCandidateMove && MissionMovePlanner == "mission"')
        end=make.index('if (MissionMoveOutcome != "selected"',start)
        ordinary=make[start:end]
        retain_start=make.index("if (BudgetPreparationUnit == none && UnitBudgetPreparationPath.Length > 1)")
        merge_start=make.index("if (!bPreContactPoisonPrepared && !bCombatThreats && !bPatrolActive)",retain_start)
        retain=make[retain_start:merge_start]
        merge=make[merge_start:make.index("RemainingContactTiles -=",merge_start)]
        start=make.index('if (MissionRecorder != none && BudgetPreparationObservation != "")')
        # Detonation exits run in the next independent comparison stage.
        end=make.index('if (CompareDetonationExits(',start)
        compare=make[start:end]
        compare=re.sub(r"&& class'APX_PreContactPoison'\.static\.FindShortPreparation\((.*?)\)\)\s*\{",
                       r") { FoundShort, RemainingContactLOS, ShortPreparationPartner, UnitBudgetPreparationPath, UnitBudgetPreparationScore, UnitBudgetPreparationGoal, ShortPreparationShooter, ShortPreparationGate, ShortPreparationEndpoints, ShortPreparationApproach, ShortWeaponEvidence = Poison.FindShortPreparation(\1); } else { FoundShort = false; } if (FoundShort) {",
                       compare,flags=re.S)
        compare=compare.replace("/ Max(1, ContactSnapshotUnits.Length", "// Max(1, ContactSnapshotUnits.Length")
        accept=make[make.index("if (bMove && bPreContactChoice)"):
                    make.index("if (!bMove && bNativeStrikeOnly",make.index("if (bMove && bPreContactChoice)"))]
        can_use=previous.compile_fragment("CanUseMove",
            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
            function_body(source,"CanUseMove"),
            dict(VisitedPositions=UCArray([NS(UnitID=i,Tile=t,bLeftWhileConcealed=False)
                                           for i,t in visited]),
                 IsPostRevealShotReturn=load_uc_function(previous.CONTROLLER,"IsPostRevealShotReturn")))
        endpoint_counts={}
        def endpoint_gate(unit,path,*args):
            """Record calls to the existing native/controller endpoint gate."""
            key=unit.ObjectID
            endpoint_counts[key]=endpoint_counts.get(key,0)+1
            if endpoint_reads is not None:
                endpoint_reads.append((key,path[-1]))
            # Preparation candidate may pass retention, yet fail the final recheck.
            if reject_final and key==self.preparer.ObjectID and endpoint_counts[key]==2:
                return False
            return can_use(unit,path,*args)
        trace=previous.compile_fragment("TraceCandidateMove","UnitState,Path,Score",
            function_body(source,"TraceCandidateMove"),dict(MissionRecorder=None,RecordCandidateScores=False))
        body=("PreContactPath = UCArray();" + "".join(initializers) +
            "BestScore = 2; BestUnit = none; BestPath = UCArray(); BestLocations = UCArray();"
            'BestMovePlanner = ""; BestMissionContactEvidence = ""; bHavePlan = false; bMove = false;'
            "bSelectedFirstBlue = false; bContactSearch = false;"
            'PreContactReason = ""; PreContactComparedScore = 0;'
            'AlternatePreContactPath = UCArray(); AlternatePreContactScore = 0; AlternatePreContactGoal = 0;'
            'AlternatePreContactEvidence = ""; iUseAlternatePreContact = 0;'
            'PreContactGoal = 0; bPreContactChoice = false; MissionMovePlanner = "mission";'
            "iCandidateEmergencyRoute = 0; CandidateRouteGoal = 0;"
            "ShortPreparationShooter = 0; ShortPreparationPartner = none; bShortPreparationCompared = false;"
            "ShortPreparationApproach = 0;"
            "UnitBudgetPreparationPath = UCArray(); UnitBudgetPreparationScore = 0; UnitBudgetPreparationGoal = 0;"
            "BudgetPreparationPath = UCArray(); BudgetPreparationScore = 0; BudgetPreparationGoal = 0;"
            'SquadPreparationRank = 0; SquadPreparationUnitID = 0; SquadPreparationStage = ""; SquadPreparationScore = 0;'
            "for Proposal in Proposals {UnitState = Proposal.unit; bCandidateMove = Proposal.found;"
            "CandidatePath = Proposal.path; Score = Proposal.score; iCandidateRoutine = Proposal.routine;"
            "iCandidateFirstBlue = Proposal.ticket; CandidateContactEvidence = Proposal.evidence;"
            "DeferredBudgetPrefix = Proposal.deferred; DeferredBudgetScore = Proposal.deferred_score;"
            "DeferredContactEvidence = Proposal.deferred_evidence;"
            "UnitBudgetPreparationPath, UnitBudgetPreparationScore, UnitBudgetPreparationGoal = ReadBudget(Proposal);"
            +retain+"UnitPreparationRank, UnitPreparationStage, UnitPreparationScore = ReadTrace(Proposal);"+merge+ordinary+"}"+compare
            +"if (Accepted) {"+accept+"} return (BestUnit,BestPath,BestScore,bSelectedFirstBlue,BestMissionContactEvidence,bPreContactPoisonPrepared,RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS,RemainingTempoCoverChecks);")
        helper=dict(self.helpers)
        helper["FindShortPreparation"]=short_search or (
            lambda *args: (False, args[6], None, UCArray(), 0, 0, 0, "poison_unconfirmed", -1, 0, ""))
        if not trace_enabled:
            helper.update(NotePreparationTrace=lambda *args:args[:4],DescribePreparationTrace=lambda *_:"")
        env=dict(self.env,ControlledGrenades=None,Poison=NS(**helper),TraceCandidateMove=trace,CanUseMove=endpoint_gate,
                 bPenalizedMissionMove=False,AllowsDetonationPreparation=lambda *_:True,
                 ReadTrace=lambda proposal:tuple(getattr(getattr(proposal,"prep_trace",previous.preparation_trace()),field)
                                                 for field in ("Rank","Stage","Score")),
                 ReadBudget=lambda proposal:getattr(proposal,"budget_preparation",(UCArray(),0,0)),
                 PatrolAmbushPlanner=NS(HasActiveStaging=lambda:patrol),bSquadUrgentHealAvailable=False,
                 bContactSnapshotComplete=True,ContactSnapshotUnits=self.refs,
                 ContactSnapshotInteractives=UCArray(),ContactSnapshotReason="snapshot",
                 bSquadReloadPriorityVeto=priority_veto,FocusHistoryIndex=self.history.index,
                 RouteTempo=None,PlayerState=NS(PlayerTurnCount=1),RemainingConcealmentChecks=6,
                 ExplosionSnapshot=None,Contact=NS(HasRoutinePairBudget=self.route.preflight),
                 BudgetPreparationObservation=budget_observation,
                 MissionRecorder=NS(Marker=lambda kind,detail:capture_markers.append((kind,detail)))
                    if capture_markers is not None else None)
        env["Mission"]=NS(**self.env["Mission"].__dict__,
                           TryFinishBudgetPreparation=finish_budget or Mock(side_effect=AssertionError("unexpected retry")))
        run=compile_actual("Controller","Proposals,bPreContactPoisonPrepared,bAnyReadyObjective,bPatrolActive,bCombatThreats,Accepted,RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS,RemainingTempoCoverChecks",body,env)
        initial=tuple(budget_remaining) if budget_remaining is not None else (1024,128,512,64)
        accepted=run(proposals,already,ready,patrol,threats,True,*initial)
        if budget_remaining is not None:
            budget_remaining[:]=accepted[6:]
        endpoint_counts.clear()
        rejected=run(proposals,already,ready,patrol,threats,False,*initial) if run_rejected else None
        return accepted[:6],rejected[:6] if rejected is not None else None

    def test_e2e_actual_contact_routes_and_native_endpoint_gate(self):
        """Before contact: ordinary opener wins without the pair benefit; clear preparation wins with it."""
        proposals,remaining,records=self.proposals()
        self.assertEqual(3,len(records))
        self.assertEqual([1,1,0],[r[1] for r in records])
        self.assertEqual([4,4,7],[r[5] for r in records])
        self.assertEqual([25,25,56],[r[2] for r in records])
        self.assertEqual([918,113,506],remaining)
        snapshot=remaining[:]
        accepted,rejected=self.controller(proposals)
        self.assertEqual((12,-576,46,False),(accepted[0].ObjectID,accepted[1][-1],accepted[2],accepted[3]))
        self.assertIn("status=0 reason=clear_current_snapshot_only",accepted[4])
        self.assertIn("aoe_preparation=prepared pairs_current=1 pairs_opening=1 pairs_prepared=0",accepted[4])
        self.assertTrue(accepted[-1])
        self.assertFalse(rejected[-1])
        self.assertEqual(snapshot,remaining)
        self.assertEqual(3,len(records)) # no additional contact assessment
        for kwargs in (dict(visited=[(12,-576)]),dict(already=True),dict(ready=True),
                       dict(patrol=True),dict(threats=True)):
            with self.subTest(kwargs=kwargs):
                baseline,_=self.controller(proposals,**kwargs)
                self.assertEqual((11,480,41),(baseline[0].ObjectID,baseline[1][-1],baseline[2]))
                self.assertIn("status=1 reason=revealed_native_geometry_los",baseline[4])
                self.assertIn("aoe_preparation=",baseline[4])
        self.urgent=True
        baseline,_=self.controller(proposals)
        self.assertEqual(11,baseline[0].ObjectID)
        self.assertIn("context_not_qualified",baseline[4])
        self.urgent=False
        self.facts.weapon.iRadius=5
        baseline,_=self.controller(proposals)
        self.assertEqual(11,baseline[0].ObjectID)
        self.assertIn("no_competitive_reduction",baseline[4])

    def test_trace_formatter_avoids_reserved_state_identifier(self):
        """Guard the exact rejected UC local name while preserving trace labels."""
        body=function_body(SOURCE.read_text(encoding="utf-8-sig"),"DescribePreparationTrace")
        self.assertNotRegex(body,r"(?i)\bstate\b")
        self.assertRegex(body,r"\blocal\s+string\s+TraceState\s*,\s*Detail\s*;")
        describe=self.helpers["DescribePreparationTrace"]
        for rank,expected in ((1,"not_evaluated"),(2,"budget_unknown"),(3,"checked_clear"),(4,"checked_clear")):
            with self.subTest(rank=rank):
                text="aoe_alt_state="+expected+" aoe_alt_stage=fixture aoe_alt_unit=11"
                if rank>=3:
                    text+=" aoe_alt_score=25"
                self.assertEqual(text,describe(rank,11,"fixture",25))

    def test_trace_states_and_bounded_selection(self):
        """Actual scalar helpers retain one informative witness and never guess a score."""
        trace=(0,0,"",0)
        note=self.helpers["NotePreparationTrace"]
        budget=self.helpers["NotePreparationBudget"]
        describe=self.helpers["DescribePreparationTrace"]
        self.assertEqual("aoe_alt_state=no_qualified_evidence",describe(*trace))
        for args in ((0,1,"bad",1),(5,1,"bad",1),(1,0,"bad",1),(1,1,"",1)):
            trace=note(*trace,*args)
        self.assertEqual((0,0,"",0),trace)
        trace=note(*trace,1,11,"prefix_early_return")
        self.assertEqual("aoe_alt_state=not_evaluated aoe_alt_stage=prefix_early_return aoe_alt_unit=11",
                         describe(*trace))
        for status,reason in ((0,"detector_pair_budget"),(-1,"native_peek_unverified"),
                              (-1,"incomplete")):
            self.assertEqual(trace,budget(*trace,12,status,reason))
        for reason in ("decision_budget","detector_pair_budget","tile_budget","detector_budget",
                       "los_budget","group_budget"):
            other=budget(0,0,"",0,12,-1,reason)
            self.assertEqual((2,12,reason,0),other)
            self.assertIn("aoe_alt_stage="+reason,describe(*other))
            self.assertNotIn("aoe_alt_score",describe(*other))
        trace=budget(*trace,12,-1,"tile_budget")
        trace=note(*trace,3,11,"local_rank_replaced",47)
        trace=note(*trace,3,12,"memory_fallback_outscored",46)
        trace=note(*trace,3,12,"memory_fallback_outscored",47)
        self.assertEqual((3,11,"local_rank_replaced",47),trace)
        trace=note(*trace,3,12,"local_rank_replaced",48)
        self.assertEqual((3,12,"local_rank_replaced",48),trace)
        trace=note(*trace,4,11,"controller_final_rejected",33)
        trace=note(*trace,2,12,"los_budget")
        self.assertEqual("aoe_alt_state=checked_clear aoe_alt_stage=controller_final_rejected aoe_alt_unit=11 aoe_alt_score=33",
                         describe(*trace))

    def test_scalar_trace_boundary_and_fresh_outputs(self):
        """Guard the native class boundary and execute the real entry reset on stale values."""
        planner=previous.MISSION.read_text(encoding="utf-8-sig")
        controller=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        helper=SOURCE.read_text(encoding="utf-8-sig")
        for source in (planner,controller,helper):
            self.assertNotIn("APX_PreContactPoison.PreparationTrace",source)
            self.assertNotRegex(source,r"(?i)dependsOn\s*\(\s*APX_")
        self.assertNotIn("struct PreparationTrace",helper)
        self.assertRegex(planner,r"optional out int PreparationRank,\s*optional out string PreparationStage,\s*optional out float PreparationScore,")
        make=function_body(controller,"MakeDecision")
        self.assertIn("UnitPreparationRank, UnitPreparationStage, UnitPreparationScore,",make)
        self.assertIn("UnitPreparationRank, UnitState.ObjectID, UnitPreparationStage, UnitPreparationScore);",make)
        body=function_body(planner,"ChooseMove")
        reset_start=body.index("PreparationRank = 0;")
        reset=body[reset_start:body.index("Path.Length = 0;",reset_start)]
        self.assertLess(body.index(reset),body.index("return false;"))
        run=previous.compile_fragment("ResetTrace","PreparationRank,PreparationStage,PreparationScore",
            reset+"return (PreparationRank,PreparationStage,PreparationScore,PreparationUnitID);",{})
        self.assertEqual((0,"",0,0),run(4,"stale",99))

    def normal_entry(self,unit,tempo,entry_fixture):
        """Execute the actual native AP/context gates of ChooseMove before the route."""
        eligible,second,single,reason,prioritize,emergency=entry_fixture.route_entry(unit,tempo)
        self.assertTrue(eligible)
        self.assertFalse(second)
        self.assertTrue(single)
        self.assertTrue(prioritize)
        self.assertEqual(0,emergency)
        return single,prioritize

    def actual_blue_checks(self):
        """Real full-path exposure and cover loops with explicit native risk inputs."""
        source=previous.MISSION.read_text(encoding="utf-8-sig")
        risk=Mock(return_value=0)
        cover=Mock(return_value=0)
        env=dict(ExposureRisk=risk,Cover=NS(RiskAtTile=cover),
                 IsRoutineBlueExposureAllowed=load_uc_function(previous.MISSION,"IsRoutineBlueExposureAllowed"))
        def body(name):
            """Translate the existing bounded step loop."""
            return function_body(source,name).replace("for (Index = 1; Index < Path.Length; ++Index)",
                                                      "for Index in range(1,Path.Length)")
        exposure=previous.compile_fragment("BlueRouteExposureSafe",
            "UnitState,Path,VisibleEnemies,MeleeThreatReaches,ThreatWeights,StartRisk",
            body("BlueRouteExposureSafe"),env)
        explosive=previous.compile_fragment("BlueRouteExplosiveSafe",
            "UnitState,Path,VisibleEnemies,RemainingTempoCoverChecks",
            body("BlueRouteExplosiveSafe").replace("return false;","return (false,RemainingTempoCoverChecks);")
                 .replace("return true;","return (true,RemainingTempoCoverChecks);"),env)
        remaining=[128]
        def checked_cover(unit,path,enemies,_,snapshot=None):
            """Propagate the original UC budget out through the fixture."""
            ok,remaining[0]=explosive(unit,path,enemies,remaining[0])
            return ok
        return (exposure,checked_cover),risk,cover,remaining

    def finish_budget_reader(self):
        """Actual single retry and both full-blue gates with controlled native observations."""
        source=previous.MISSION.read_text(encoding="utf-8-sig")
        checks,risk,cover,cover_left=self.actual_blue_checks()
        body=function_body(source,"TryFinishBudgetPreparation")
        body=body.replace("local string ContactReason;",'ContactReason = "";')
        body=body.replace("local array<float> MeleeThreatReaches, ThreatWeights;",
                          "MeleeThreatReaches = UCArray(); ThreatWeights = UCArray();")
        # Translate the native integer out value at the existing full-path gate.
        body=body.replace("if (!BlueRouteExplosiveSafe(UnitState, Path, VisibleEnemies, RemainingTempoCoverChecks, ExplosionSnapshot)",
                          "bCoverSafe, RemainingTempoCoverChecks = CoverWithBudget(UnitState, Path, VisibleEnemies, RemainingTempoCoverChecks); if (!bCoverSafe")
        for value in ("true","false"):
            body=body.replace("return "+value+";",
                "return ("+value+",RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,RemainingTempoCoverChecks,Evidence,RetryStage);")
        def cover_with_budget(unit,path,enemies,remaining):
            """Expose the actual full-blue cover check's decremented out parameter."""
            cover_left[0]=remaining
            return checks[1](unit,path,enemies,remaining),cover_left[0]
        observed=[]
        def assess(*args):
            """Record the real contact result for explicit Clear/Caution/Unknown assertions."""
            result=self.route.assess(*args)
            observed.append(result)
            return result
        env=dict(XCOMHISTORY=self.history,UCArray=UCArray,
                 Contact=NS(HasRoutinePairBudget=self.route.preflight,
                            AssessRoute=assess,DescribeRouteContact=self.route.describe),
                 DescribeRouteSource=self.route.describe_route_source,
                 FilterLiveThreats=lambda *_:None,GetMeleeThreatReaches=lambda *_:None,
                 GetThreatWeights=lambda *_:None,ExposureRisk=risk,
                 BlueRouteExposureSafe=checks[0],CoverWithBudget=cover_with_budget)
        run=previous.compile_fragment("FinishBudget",
            "UnitState,Path,ContactUnits,ContactInteractives,bSnapshotComplete,SnapshotReason,HistoryIndex,RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,RemainingTempoCoverChecks,Evidence,RetryStage",
            body,env)
        finish=Mock(side_effect=run)
        finish.observations=observed
        return finish,risk,cover

    def budget_proposals(self,mode="clear",enabled=True,cover_risk=0,budget_observation=None,
                         observe_budget=True):
        """Real planner entry and ordinary loop with a fair local share, then unused shared work.

        A third acting unit is represented by a no-work allocation. The retained
        path has ten moves, larger than its local share of nine, but fits the
        remainder. No global or native path search is rerun for the retry.
        """
        from test_reload_reserve_v58 import ReloadReserveTests
        entry=ReloadReserveTests()
        entry.setUp()
        unit,_,_=entry.install(self.preparer.ObjectID)
        unit.TileLocation=self.preparer.TileLocation
        # Use the normal native entry on the real fixture unit, then reuse the
        # existing poison fixture soldier for actual formation and path cost.
        tempo=entry.tempo_fixture(unit.ObjectID)
        single,priority=self.normal_entry(unit,tempo,entry)
        path=UCArray([Tile(96-i*96) for i in range(11)])
        if mode=="caution":
            path=UCArray([Tile(96+i*96) for i in range(11)])
        elif mode=="unknown":
            # One uncertain native peek near the sight buffer, then all far
            # from the detector. The ordinary opener's geometry stays identical.
            path=UCArray([Tile(96),Tile(150)]+[Tile(-i*96) for i in range(9)])
        checks,_,_,_=self.actual_blue_checks()
        shared=[64,1024,27,512]
        proposals,records,path_calls=[],[],[]
        local_preparation=mode in ("local","local_penalty")
        prep_prefix=UCArray() if local_preparation else path
        prep_candidates=[path] if local_preparation else []
        prep_gain=20 if mode=="local" else 12
        for soldier,prefix,candidates,gain,cohesion,later in (
                (self.opener,self.opening[:-1],[self.opening],45,0,2),
                (self.preparer,prep_prefix,prep_candidates,prep_gain,8,1)):
            def choose(pairs,tiles,los,preserve):
                """Execute real route flow at the controller-supplied local allowance."""
                local=[pairs,tiles,los]
                evidence,deferred,trace,captured=[],[],[],[]
                found,selected,score,routine,ticket=self.route.choose_route(
                    soldier,prefix,candidates,local,records,preserve=preserve,
                    local_gain=gain,cohesion_gain=cohesion,tempo=tempo,
                    evidence=evidence,deferred=deferred,prep_trace=trace,path_checks=path_calls,
                    prioritize=priority,single=single,blue_checks=checks,
                    concealment_urgent=False if mode=="local_penalty" else None,
                    budget_candidate=captured if enabled else None,
                    cover_risk=cover_risk if soldier is self.preparer else 0,
                    budget_observation=budget_observation,observe_budget=observe_budget)
                proposals.append(NS(unit=soldier,found=found,path=selected,score=score,
                    routine=routine,ticket=ticket,evidence=evidence[0],deferred=deferred[0],
                    deferred_score=deferred[1],deferred_evidence=evidence[1],
                    prep_trace=trace[0],budget_preparation=tuple(captured) if captured else (UCArray(),0,0)))
                return tuple(local)
            shared[:]=self.route.budget_flow(choose,False,*shared,later_units=later)
        shared[:]=self.route.budget_flow(lambda pairs,tiles,los,_:(pairs,tiles,los),
                                       False,*shared,later_units=0)
        return proposals,records,path_calls,[shared[1],shared[2],shared[3],64],path

    def short_preparation_scan(self, clear_contact, opening_gain, include_short=True, poison_caster=None):
        """Run the ordinary scan with a risky seven-step path and a later five-step path.

        An optional separate poison caster keeps the nearby detector in the same snapshot.
        """
        from test_reload_reserve_v58 import ReloadReserveTests

        central = UnitFixture(14, "Central")
        partner = UnitFixture(13, "PairPartner")
        for soldier, position in ((central, -864), (partner, -96)):
            self.prepare_unit(soldier)
            soldier.TileLocation = Tile(position)
            self.roster.append(soldier)
            self.history.objects[soldier.ObjectID] = soldier
        central.GetMyTemplate.return_value.bCanTakeCover = True
        self.enemy.TileLocation = Tile(384) if poison_caster is None else poison_caster
        if poison_caster is not None:
            self.reader.other.TileLocation = Tile(384)
        if not clear_contact:
            # Near the short destination, native LOS cannot certify absence of peek LOS.
            detector = self.reader.other if poison_caster is None else self.history.objects[30]
            detector.TileLocation = Tile(-1104)
        self.preparer.TileLocation = Tile(-192)

        paths = [[Tile(0), Tile(96)], list(map(Tile, range(-864, -1537, -96))),
                 list(map(Tile, range(-192, -673, -96)))]
        routes = ((self.opener, [paths[0]], opening_gain, 0), (central, [paths[1]], 16, 2),
                  (self.preparer, [paths[2]] if include_short else [], 12, 0), (partner, [], 0, 0))
        entry = ReloadReserveTests()
        entry.setUp()
        checks, _, _, _ = self.actual_blue_checks()
        shared = [64, 1024, 6, 512]
        proposals, records, native_paths, observation = [], [], [], []
        for index, (soldier, candidates, gain, cover_risk) in enumerate(routes):
            unit, _, _ = entry.install(soldier.ObjectID)
            unit.TileLocation = soldier.TileLocation
            tempo = entry.tempo_fixture(unit.ObjectID)
            single, priority = self.normal_entry(unit, tempo, entry)

            def choose(pairs, tiles, los, preserve):
                """Execute the source route gates with the real local share and carry out values."""
                local = [pairs, tiles, los]
                evidence, deferred, captured = [], [], []
                found, path, score, routine, ticket = self.route.choose_route(
                    soldier, UCArray(), candidates, local, records, preserve=preserve,
                    local_gain=gain, tempo=tempo, single=single, prioritize=priority,
                    cover_risk=cover_risk, blue_checks=checks, path_checks=native_paths,
                    evidence=evidence, deferred=deferred, budget_candidate=captured,
                    budget_observation=observation)
                proposals.append(NS(unit=soldier, found=found, path=path, score=score,
                    routine=routine, ticket=ticket, evidence=evidence[0], deferred=deferred[0],
                    deferred_score=deferred[1], deferred_evidence=evidence[1],
                    budget_preparation=captured))
                return tuple(local)

            shared[:] = self.route.budget_flow(choose, False, *shared, later_units=len(routes) - index - 1)
        self.assertEqual([path[-1] for path in (paths if include_short else paths[:2])], native_paths)
        return proposals, records, [*shared[1:], 64], observation[0], paths[2]

    @staticmethod
    def attach_short_cache(partner, samples, path):
        """Bind one independent reachable cache and count native ranking and path calls."""
        def all_tiles(output, _distance):
            """Expose the native sampled endpoints in fixture order."""
            output.extend(samples)

        def build(tile, output):
            """Keep the supplied native path, including any deliberately invalid steps."""
            output.extend(path)
            return True

        cache = NS(UpdateTileCacheIfNeeded=Mock(), GetAllPathableTiles=Mock(side_effect=all_tiles),
                   BuildPathToTile=Mock(side_effect=build),
                   GetPathCostToTile=Mock(side_effect=lambda tile: abs(tile - partner.TileLocation) / 96))
        partner.GetVisualizer = lambda: NS(GetMobility=lambda: 10, m_kReachableTilesCache=cache)

        return cache

    def short_search_reader(self, path, samples, path_hazards=(), exposed_tiles=()):
        """Bind short search and scoring to the supplied native fixtures."""
        cache = self.attach_short_cache(self.preparer, samples, path)

        def native_goal(unit, out, _enemies):
            """Supply one ordinary distant objective through FindGoal's output."""
            out.Tile = Tile(-2304)
            return True

        mission_source = previous.MISSION.read_text(encoding="utf-8-sig")
        route_env = dict(
            XGUnit=lambda visualizer: visualizer, IsKnownCombatTile=lambda _: True,
            Intel=self.env["Intel"], Hazard=NS(HasBlockingHazard=lambda _, tile: tile in path_hazards),
            Concealment=NS(InspectPathRisk=lambda *_: False),
            Cover=NS(ReadDecisionExplosionBounds=lambda *_: None, IsInReadyExplosionBounds=lambda *_: False),
            IsSupportedAdvanceStep=load_uc_function(previous.MISSION, "IsSupportedAdvanceStep"),
            IsSupportedAdvanceDestination=load_uc_function(previous.MISSION, "IsSupportedAdvanceDestination"),
            IsRoutineBlueExposureAllowed=load_uc_function(previous.MISSION, "IsRoutineBlueExposureAllowed"),
            ExposureRisk=lambda _, tile, *args: 4 if tile in exposed_tiles else 0,
            NearestSupportDistance=lambda *_: 5, ShouldEvacuate=lambda _: False, FindGoal=native_goal,
            FMax=max, FMin=min, MinimumPositionGain=4,
            PositionScore=lambda unit, tile, *args: 0 if tile == unit.TileLocation else 13.25,
            ScoreOrdinaryRouteCandidate=load_uc_function(previous.MISSION, "ScoreOrdinaryRouteCandidate"),
            GetMeleeThreatReaches=lambda *_: None, GetThreatWeights=lambda *_: None)
        build_body = function_body(mission_source, "BuildShortPreparationPath").replace(
            "for (Step = 1; Step < Path.Length; ++Step)", "for Step in range(1, Path.Length)")
        build_body = build_body.replace("local string ConcealmentReason;", 'ConcealmentReason = "";')
        build_body = re.sub(r"return ([^;]+);", r"return (\1, Gate);", build_body)
        mission = self.env["Mission"]
        mission.BuildShortPreparationPath = compile_actual(
            "BuildShortPreparationPath", "UnitState,Destination,MaxSteps,RemainingConcealment,Path,Gate",
            build_body, route_env)
        mission.ScoreOrdinaryRouteCandidate = route_env["ScoreOrdinaryRouteCandidate"]
        route_env["EarlierShortTile"] = compile_actual(
            "EarlierShortTile", "Candidate,Incumbent", function_body(mission_source, "EarlierShortTile"), {})
        self.helpers["EarlierShortTile"] = route_env["EarlierShortTile"]
        rank = function_body(mission_source, "RankShortPreparationTile")
        rank = rank.replace("local MissionGoal Goal;",
                            "Goal = MakeStruct(bCombat=false, bImmediateThreats=false, bBerserkerSabotageGoal=false);")
        rank = rank.replace("local array<float> Reaches, Weights;",
                            "local array<float> Reaches; local array<float> Weights;")
        rank = rank.replace("default.MinimumPositionGain", "MinimumPositionGain")
        rank = rank.replace("for (Index = 0; Index < Destinations.Length; ++Index)",
                            "for Index in range(Destinations.Length)")
        rank = re.sub(r"return ([^;]+);", r"return (\1, BestGain, GoalTile, Gate);", rank)
        mission.RankShortPreparationTile = compile_actual(
            "RankShortPreparationTile",
            "UnitState,Destinations,Reductions,RouteTempo,CurrentTurn,BestGain,GoalTile,ExplosionSnapshot,Gate",
            rank, dict(route_env, MakeStruct=NS, INDEX_NONE=-1))
        self.bind("SharesFieldThroughOpening", "Stationary,Nearby,OpenerID,OpeningDestination,Envelopes,bApproachPairs")
        self.bind("OrderPreparationPositions", "Positions")
        self.bind("ReadShortWeaponOnce", "Soldier,Enemies,RemainingLOS,Reads")
        self.bind("CollectShortPreparationPairs",
                  "Opener,OpeningDestination,Positions,Envelopes,Enemies,RemainingLOS,Pairs,MoverIDs,Gate,PairTrace,bApproachPairs=False")
        self.bind("SplitPreparationShooter", "MoverID,Tile,Pairs,Envelopes,bApproachPairs")
        self.bind("CollectShortPreparationTiles",
                  "Partner,MaxSteps,Allowance,CurrentPairs,Positions,Envelopes,Pairs,bApproachPairs,Destinations,Reductions,ShooterIDs", (
            ("Abs(Tile.X - Partner.TileLocation.X)", "Abs(Tile - Partner.TileLocation) / 96"),
            ("class'XComWorldData'.const.WORLD_StepSize_3D_Diagonal", "150.0933"),
            ("class'XComWorldData'.const.WORLD_StepSize", "96.0")))
        self.bind("SelectShortPreparationTile",
                  "Positions,Envelopes,Pairs,MoverIDs,bApproachPairs,MaxSteps,RouteTempo,CurrentTurn,ExplosionSnapshot,Choice,EndpointsChecked,Gate")
        self.bind("ConfirmShortPreparationAction", "Partner,Destination,Enemies,RemainingLOS,Gate,WeaponEvidence")
        body = function_body(SOURCE.read_text(encoding="utf-8-sig"), "FindShortPreparation")
        # Bridge the actual UC out parameters, keeping the production short-circuit gates.
        body = body.replace("local ShortChoice Choice;",
                            "Choice = MakeStruct(Mover=none, Reduction=0, Gain=0.0, Destination=0);")
        body = body.replace("local string PairTrace;", 'PairTrace = "";')
        body = body.replace("bFoundPairs = CollectShortPreparationPairs(",
                            "bFoundPairs, RemainingLOS, Gate, PairTrace = CollectShortPreparationPairs(")
        for function, outputs, accepted in (
                ("ConfirmShortPreparationAction", "bAction, RemainingLOS, Gate, WeaponEvidence", "bAction"),
                ("SelectShortPreparationTile", "bSampled, EndpointsChecked, Gate", "bSampled"),
                ("class'APX_MissionPlanner'.static.BuildShortPreparationPath", "bReady, Gate", "bReady")):
            body = re.sub(r"if \(!" + re.escape(function) + r"\((.*?)\)\)",
                          lambda m: f"{outputs} = {function}({m[1]}); if (!{accepted})", body, flags=re.S)
        outputs = "RemainingLOS, Partner, Path, Score, Goal, ShooterID, Gate, EndpointsChecked, ApproachFallback, WeaponEvidence"
        body = re.sub(r"return (true|false);", rf"return (\1, {outputs});", body)
        search = compile_actual("FindShortPreparation",
            "Opener,Enemies,HistoryIndex,MaxSteps,RouteTempo,CurrentTurn,RemainingLOS,RemainingConcealment,"
            "Partner,Path,Score,Goal,ShooterID,OpeningDestination,ExplosionSnapshot,Gate,EndpointsChecked,ApproachFallback,WeaponEvidence", body, dict(self.env, **self.helpers))
        return Mock(wraps=search), cache

    def test_short_endpoint_spends_only_residual_los_and_keeps_pick(self):
        """Check the selected tile again with fresh evidence and the original pair marker."""
        self.short_search_reader(self.preparation, [])
        self.install_primary(self.preparer, 1)
        confirm = self.helpers["ConfirmShortPreparationAction"]
        prefix = "short_pair_pick=s13.m12"
        for budget, ok, reason in ((1, False, "los_budget"), (2, True, "retained")):
            result = confirm(self.preparer, self.preparation[-1], self.refs, budget, "", prefix)
            self.assertEqual((ok, budget - 1), result[:2])
            self.assertEqual(prefix + " short_weapon_endpoint=m12." + reason, result[-1])
            self.assertEqual(self.preparation[-1], self.weapon_sight.call_args.args[0])

    def test_short_tile_order_is_lexicographic(self):
        """The first unequal coordinate decides ties, including different floors."""
        self.short_search_reader([], [])
        earlier = self.helpers["EarlierShortTile"]
        origin = NS(X=0, Y=0, Z=0)
        for other in (NS(X=1, Y=-2, Z=-2), NS(X=0, Y=1, Z=-2), NS(X=0, Y=0, Z=1)):
            self.assertTrue(earlier(origin, other))
            self.assertFalse(earlier(other, origin))
        self.assertFalse(earlier(origin, origin))

    def test_short_position_order_and_cached_weapon_read(self):
        """Stable IDs carry the original tiles. Probing twice must spend LOS just once."""
        self.short_search_reader(self.preparation, [])
        positions = UCArray(NS(UnitID=i, Tile=Tile(96 * i)) for i in (12, 14, 11, 13))
        self.helpers["OrderPreparationPositions"](positions)
        self.assertEqual([(i, 96 * i) for i in range(11, 15)], [(p.UnitID, p.Tile) for p in positions])
        self.install_primary(self.preparer, 1)
        read = self.helpers["ReadShortWeaponOnce"]
        rows = UCArray()
        first, left = read(self.preparer, self.refs, 5, rows)
        second, left = read(self.preparer, self.refs, left, rows)
        self.assertEqual((first, 4, 1), (second, left, self.weapon_sight.call_count))
        self.assertEqual((12, 2, 2, "retained"), (first.UnitID, first.Options, first.Lanes, first.Detail))
        self.opener.GetItemInSlot = lambda _: None
        missing, left = read(self.opener, self.refs, left, rows)
        self.assertEqual("weapon_missing", missing.Detail)
        self.assertEqual((missing, 4), read(self.opener, self.refs, left, rows))
        self.assertEqual(2, len(rows))

    def test_short_split_reports_only_the_separated_shooter(self):
        """The lower-ID shooter cannot take credit for a split that only helps the other."""
        self.short_search_reader(self.preparation, [Tile(-192), Tile(-288), Tile(-384)])
        positions = UCArray(NS(UnitID=i, Tile=Tile(x)) for i, x in ((12, 96), (13, 0), (14, 192)))
        pairs = UCArray(NS(MoverID=12, Shooter=p) for p in positions[1:])
        field = [NS(CasterMeters=Vector(0), RadiusMeters=2.5, ThrowMeters=20)]
        split = self.helpers["SplitPreparationShooter"]
        for mover, tile, shooter in ((11, -384, 0), (12, -96, 0), (12, -288, 14), (12, -384, 13)):
            self.assertEqual(shooter, split(mover, Tile(tile), pairs, field, False))
        collect = self.helpers["CollectShortPreparationTiles"]
        results = UCArray(), UCArray(), UCArray()
        self.assertEqual(3, collect(self.preparer, 5, 3, 3, positions, field, pairs, False, *results))
        self.assertEqual(([-192, -288, -384], [1, 1, 2], [14, 14, 13]), results)
        self.assertEqual(2, collect(self.preparer, 5, 2, 3, positions, field, pairs, False, *results))
        self.assertEqual(([-192, -384], [1, 2], [14, 13]), results)
        self.assertEqual(-1, collect(None, 5, 2, 3, positions, field, pairs, False, *results))
        self.assertEqual(([], [], []), results)

    def test_rank_short_tiles_and_build_only_the_exact_path(self):
        """Compare reduction before local gain, reject mismatched data and a wrong native endpoint."""
        mission = self.env["Mission"]
        _, cache = self.short_search_reader(self.preparation, [], exposed_tiles=[Tile(-480)])
        tiles = UCArray(map(Tile, (-384, -288, -480)))

        def ranked(*reductions):
            """Read the real mission rank with a stale output value from the previous mover."""
            return mission.RankShortPreparationTile(self.preparer, tiles, UCArray(reductions),
                                                    None, 1, 999, 0, None, "")

        self.assertEqual(0, ranked(2, 1, 3)[0])
        self.assertEqual(1, ranked(1, 1, 3)[0])
        self.assertEqual(-1, ranked(0, 0, 3)[0])
        self.assertEqual(-1, ranked(1)[0])
        tiles[:] = [Tile(-288), Tile(480)]
        for _ in range(2):
            self.assertEqual(-288, tiles[ranked(1, 1)[0]])
            tiles.reverse()
        cache.BuildPathToTile.assert_not_called()
        path = UCArray()
        self.assertEqual((False, "path_native"), mission.BuildShortPreparationPath(
            self.preparer, tiles[0], 8, 8, path, ""))
        self.assertTrue(mission.BuildShortPreparationPath(
            self.preparer, self.preparation[-1], 8, 8, path, "")[0])
        self.assertEqual(self.preparation, path)

    def test_short_movers_share_slots_per_ally_and_break_ties_by_id(self):
        """Two movers, up to two shooters per mover, two native caches and only 48 probes."""
        self.opener.TileLocation = Tile(96)
        self.preparer.TileLocation = Tile(-96)
        _, second = self.short_search_reader([], [Tile(-384)] * 49)
        first = self.attach_short_cache(self.opener, [Tile(384)] * 49, [])
        select = self.helpers["SelectShortPreparationTile"]
        field = [NS(CasterMeters=Vector(0), RadiusMeters=2.5, ThrowMeters=20)]
        for extra, winner, reduction in ((False, 11, 2), (True, 12, 3)):
            with self.subTest(extra=extra):
                positions = UCArray(NS(UnitID=i, Tile=Tile(x)) for i, x in ((11, 96), (12, -96), (13, 0)))
                if extra:
                    positions.AddItem(NS(UnitID=14, Tile=Tile(192)))
                pairs = UCArray(NS(MoverID=m, Shooter=p) for p in positions[2:] for m in (11, 12))
                choice = NS(Mover=None, Destination=0, Gain=0.0, Reduction=0)
                for cache in (first, second):
                    cache.GetAllPathableTiles.reset_mock()
                    cache.GetPathCostToTile.reset_mock()
                ok, checked, _ = select(positions, field, pairs, UCArray([12, 11]), False,
                                        5, None, 1, None, choice, -1, "")
                self.assertTrue(ok)
                self.assertEqual((winner, 13, reduction, 48),
                                 (choice.Mover.ObjectID, choice.ShooterID, choice.Reduction, checked))
                for cache in (first, second):
                    cache.GetAllPathableTiles.assert_called_once()
                    self.assertEqual(24, cache.GetPathCostToTile.call_count)
                    cache.BuildPathToTile.assert_not_called()

    def test_e2e_short_pair_rejections_keep_opening_and_one_route_limit(self):
        """Exercise the ordinary scan, both mover caches and all final gates using controlled native data."""
        for case, gate in (("deadline", "context_not_qualified"),
                           ("no_tiles", "pair_splitting_endpoint_not_sampled"),
                           ("missing", "native_tiles_unconfirmed"), ("no_ap", "weapon_options_unconfirmed"),
                           ("hazard", "endpoint_safety"), ("lost_lane", "partner_retained_action_not_observed"),
                           ("changed_path", "path_native"), ("visited", "visit_policy")):
            with self.subTest(case=case):
                self.setUp()
                proposals, _, remaining, observation, path = self.short_preparation_scan(True, 45, include_short=False)
                for unit, cost in ((self.opener, 1), (self.preparer, 1), (proposals[-1].unit, 2)):
                    self.install_primary(unit, cost)
                self.urgent = case == "deadline"
                if case == "no_ap":
                    self.env["Mission"].ActionPointsAfterBlueMove = lambda unit, out: (
                        self.read_blue_points(unit, out) if unit.ObjectID == 13 else True)
                if case == "lost_lane":
                    self.blocked_weapon_positions.add(path[-1])
                first = self.attach_short_cache(self.opener, [Tile(96)], [])
                if case == "missing":
                    self.opener.GetVisualizer = lambda: None
                samples = [] if case in ("no_tiles", "missing") else [path[-1]]
                find, second = self.short_search_reader(path[:-1] if case == "changed_path" else path,
                    samples, path_hazards=[path[-1]] if case == "hazard" else [])
                finish, _, _ = self.finish_budget_reader()
                before = remaining[:]
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    visited=[(12, path[-1])] if case == "visited" else (),
                    run_rejected=False, budget_observation=observation, short_search=find)
                self.assertEqual((self.opener, proposals[0].path, proposals[0].score), chosen[:3])
                self.assertIn(f"short_partner_gate={gate} ", chosen[4])
                if case == "deadline":
                    find.assert_not_called()
                    self.assertEqual(before, remaining)
                if case == "no_ap":
                    self.assertIn("no_ap_after_blue", chosen[4])
                if case in ("deadline", "no_ap"):
                    first.GetAllPathableTiles.assert_not_called()
                    second.GetAllPathableTiles.assert_not_called()
                first.BuildPathToTile.assert_not_called()
                if case in ("lost_lane", "visited", "changed_path"):
                    second.BuildPathToTile.assert_called_once()
                    self.assertIn("short_pair_pick=s13.m12 short_pair_reduction=1", chosen[4])
                else:
                    second.BuildPathToTile.assert_not_called()
                finish.assert_not_called()

    def test_e2e_second_mover_splits_pair_regardless_of_roster_order(self):
        """Keep the one path for the ally with a splitting tile in either history order."""
        for reverse, unsafe in ((False, False), (True, False), (False, True)):
            with self.subTest(reverse=reverse, unsafe=unsafe):
                self.setUp()
                proposals, _, remaining, observation, path = self.short_preparation_scan(True, 45, include_short=False)
                shooter = proposals[-1].unit
                for unit, cost in ((self.opener, 1), (self.preparer, 1), (shooter, 2)):
                    self.install_primary(unit, cost)
                if reverse:
                    self.roster.reverse()
                first_tile = Tile(480) if unsafe else Tile(96)
                first = self.attach_short_cache(self.opener, [first_tile], [])
                find, second = self.short_search_reader(path, [Tile(-288), path[-1]],
                                                       exposed_tiles=[first_tile] if unsafe else [])
                finish, _, _ = self.finish_budget_reader()
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    run_rejected=False, budget_observation=observation, short_search=find)
                self.assertEqual(self.preparer, chosen[0])
                self.assertEqual(path, chosen[1])
                self.assertIn("short_pair_movers=2 short_pair_pick=s13.m12 short_pair_reduction=1", chosen[4])
                self.assertIn("short_partner_endpoints_checked=3 ", chosen[4])
                self.assertEqual(int(unsafe), first.GetPathCostToTile.call_count)
                first.GetAllPathableTiles.assert_called_once()
                first.BuildPathToTile.assert_not_called()
                second.BuildPathToTile.assert_called_once()
                finish.assert_called_once()

    def test_e2e_skip_unusable_first_partner_before_spending_the_only_path(self):
        """A missing read or unusable primary must not take the second ally's route slot."""
        for scenario, first_result in (("missing", "weapon_missing"), ("ammo", "no_supported_option"),
                                       ("new_lane", "no_supported_option")):
            with self.subTest(scenario=scenario):
                self.setUp()
                proposals, _, remaining, observation, path = self.short_preparation_scan(True, 45, include_short=False)
                opener, _, _, shooter = proposals
                for proposal in proposals:
                    proposal.unit.GetItemInSlot = lambda _: None
                if scenario != "missing":
                    self.install_primary(opener.unit, 1)
                    self.weapon_caches[opener.unit.ObjectID][0].AvailableCode = "AA_CannotAfford_AmmoCost"
                opener.unit.GetVisualizer = Mock(side_effect=AssertionError("first mover has no post-blue action"))
                self.install_primary(shooter.unit, 2, reaction=True)
                self.install_primary(self.preparer, 1)
                if scenario == "new_lane":
                    self.blocked_weapon_positions.add(self.preparer.TileLocation)
                find, cache = self.short_search_reader(path, [Tile(-288), path[-1]])
                finish, _, _ = self.finish_budget_reader()
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    run_rejected=False, budget_observation=observation, short_search=find)
                logs = self.chosen_record(chosen, remaining)
                self.assertEqual(1, len(logs))
                initial = "lane_unconfirmed" if scenario == "new_lane" else "retained"
                fixed = "s13.lost.refs2.cache1.input1.ready1.check1.prefix1.find0.los1"
                self.assertIn(f"{fixed}/m11.{first_result},{fixed}/m12.{initial} ", logs[0])
                self.assertIn("short_weapon_endpoint=m12.retained", logs[0])
                self.assertEqual(1, logs[0].count("short_weapon_pairs="))
                self.assertEqual(self.preparer, chosen[0])
                self.assertEqual(path, chosen[1])
                self.assertEqual(["standard", "standard"], shooter.unit.ActionPoints)
                self.assertEqual(1, sum(call.args[0] == shooter.unit.TileLocation
                                        for call in self.weapon_sight.call_args_list))
                opener.unit.GetVisualizer.assert_not_called()
                cache.BuildPathToTile.assert_called_once()
                finish.assert_called_once()

    def test_e2e_discover_short_partner_from_native_samples(self):
        """Run the D1-shaped retry through native fixtures with the same choices and shared budgets."""
        for scenario, opening_gain, clear_contact, gate, certainty, endpoints in (
                ("wins", 45, True, "selected", "observed", 3),
                ("ties", 49, True, "comparison_rank", "observed", 3),
                ("stronger_opener", 84, True, "comparison_rank", "observed", 3),
                ("unknown_contact", 45, False, "retry_contact_rejected", "unverified", 3),
                ("hazard", 45, True, "path_traversal", "observed", 3),
                ("only_long", 45, True, "pair_splitting_endpoint_not_sampled", "sampled", 2),
                ("detour_too_long", 45, True, "path_limit", "observed", 3),
                ("exposed_endpoint", 45, True, "endpoint_safety", "sampled", 3),
                ("both_lose_primary", 45, True, "weapon_options_unconfirmed", "unverified", None),
                ("zero_samples", 45, True, "pair_splitting_endpoint_not_sampled", "sampled", 0)):
            with self.subTest(scenario=scenario):
                self.setUp()
                proposals, _, remaining, observation, path = self.short_preparation_scan(
                    clear_contact, opening_gain, include_short=False)
                opener, _, _, shooter = proposals
                self.assertEqual(5, remaining[1])
                self.assertIn("steps=7 outcome=risk_rejected", observation)
                for proposal in proposals:
                    proposal.unit.GetItemInSlot = lambda _: None
                self.install_primary(shooter.unit, 2)
                self.install_primary(self.preparer, 2 if scenario == "both_lose_primary" else 1)
                long = Tile(-864)
                near = Tile(-288)
                samples = [long, near] if scenario == "only_long" else [long, near, path[-1]]
                if scenario == "zero_samples":
                    samples = []
                hazards = [path[1]] if scenario == "hazard" else []
                native_path = path if scenario != "detour_too_long" else [path[0], Tile(-96)] + path
                exposed = [path[-1]] if scenario == "exposed_endpoint" else []
                find_short, cache = self.short_search_reader(native_path, samples, hazards, exposed)
                finish, _, _ = self.finish_budget_reader()
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    run_rejected=False, budget_observation=observation, short_search=find_short)
                find_short.assert_called_once()
                evidence = self.chosen_record(chosen, remaining)[0]
                self.assertEqual(1, evidence.count("short_partner_gate="))
                self.assertIn(f"short_partner_gate={gate} short_partner_certainty={certainty}", evidence)
                if endpoints is None:
                    self.assertNotIn("short_partner_endpoints_checked=", evidence)
                    cache.GetAllPathableTiles.assert_not_called()
                else:
                    self.assertIn(f"short_partner_endpoints_checked={endpoints} ", evidence)
                    cache.GetAllPathableTiles.assert_called_once()
                if scenario in ("only_long", "both_lose_primary", "exposed_endpoint", "zero_samples"):
                    cache.BuildPathToTile.assert_not_called()
                else:
                    cache.UpdateTileCacheIfNeeded.assert_called_once()
                    self.assertEqual(path[-1], cache.BuildPathToTile.call_args.args[0])
                    cache.BuildPathToTile.assert_called_once()
                if scenario == "wins":
                    self.assertEqual((self.preparer, path, 45, False), chosen[:4])
                    self.assertIn("aoe_retry_source=short_partner short_partner_shooter=13", chosen[4])
                    self.assertEqual(["standard", "standard"], shooter.unit.ActionPoints)
                    self.assertEqual(0, remaining[1])
                else:
                    self.assertEqual((self.opener, opener.path, opener.score), chosen[:3])
                if scenario == "ties":
                    self.assertEqual(45, opener.score)
                if scenario in ("wins", "ties", "stronger_opener", "unknown_contact"):
                    finish.assert_called_once()
                else:
                    finish.assert_not_called()
                    self.assertEqual(5, remaining[1])

    def test_e2e_shifted_poison_center_uses_existing_short_retry(self):
        """D1-shaped geometry: a shifted witness reaches normal AP/path/contact/rank gates."""
        for scenario in ("old_midpoint", "rifle", "long_watch", "no_retained_lane", "unknown_contact",
                         "hazard", "no_field", "out_of_range", "los_exhausted", "stronger_opener"):
            with self.subTest(scenario=scenario):
                self.setUp()
                if scenario == "no_field":
                    self.facts.item.OwnerStateObject.ObjectID = 999
                elif scenario == "out_of_range":
                    self.facts.weapon.iRange = 1
                opening_gain = 84 if scenario == "stronger_opener" else 45
                proposals, _, remaining, observation, path = self.short_preparation_scan(
                    scenario != "unknown_contact", opening_gain, include_short=False, poison_caster=Tile(1152))
                opener, _, _, shooter = proposals
                self.assertEqual(5, remaining[1])
                self.assertIn("steps=7 outcome=risk_rejected", observation)
                for proposal in proposals:
                    proposal.unit.GetItemInSlot = lambda _:None
                self.install_primary(shooter.unit, 2, reaction=scenario == "long_watch")
                self.install_primary(self.preparer, 1)
                if scenario == "no_retained_lane":
                    self.blocked_weapon_positions.add(path[-1])
                if scenario == "old_midpoint":
                    self.bind("SharesPoisonField","FirstTile,SecondTile,Envelopes,bApproachPairs=False",
                              (("CanSharePoisonFieldGeometry(","CanSharePoisonMidpoint("),))
                if scenario == "los_exhausted":
                    remaining[2] = 3
                # In the shifted geometry the old -288 sample itself splits the
                # pair. Use a nearer in-envelope sample and a real path to the
                # only ranked splitting endpoint instead of mismatching cache paths.
                find, cache = self.short_search_reader(path, [Tile(-864),Tile(96),path[-1]],
                    path_hazards=[path[1]] if scenario == "hazard" else [])
                finish, risk, cover = self.finish_budget_reader()
                before = remaining[:]
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    run_rejected=False,budget_observation=observation,short_search=find)
                find.assert_called_once()
                self.assertEqual(["standard","standard"], shooter.unit.ActionPoints)
                self.assertEqual(["standard","standard"], self.preparer.ActionPoints)
                self.assertLessEqual(remaining[2],before[2])
                self.assertLessEqual(cache.BuildPathToTile.call_count,1)
                if scenario in ("rifle","long_watch"):
                    self.assertEqual((self.preparer,path,54,False),chosen[:4])
                    self.assertIn("short_partner_gate=selected",chosen[4])
                    self.assertIn("short_partner_shooter=13",chosen[4])
                    self.assertIn("pairs_current=3 pairs_opening=3 pairs_prepared=1",chosen[4])
                    self.assertEqual(0,remaining[1])
                    self.assertEqual(5*len(self.refs),before[0]-remaining[0])
                    self.assertEqual(5,cover.call_count)
                    cache.BuildPathToTile.assert_called_once()
                    self.assertEqual(path[-1],cache.BuildPathToTile.call_args.args[0])
                    finish.assert_called_once()
                    self.assertIn(path[-1],[call.args[0] for call in self.weapon_sight.call_args_list])
                else:
                    self.assertEqual((self.opener,opener.path,opener.score),chosen[:3])
                    gate = {"old_midpoint":"shared_pair_not_observed", "no_retained_lane":"partner_retained_action_not_observed",
                            "unknown_contact":"retry_contact_rejected", "hazard":"path_traversal",
                            "no_field":"poison_unconfirmed", "out_of_range":"shared_pair_not_observed",
                            "los_exhausted":"los_budget", "stronger_opener":"comparison_rank"}[scenario]
                    self.assertIn("short_partner_gate="+gate,chosen[4])
                    if scenario in ("unknown_contact","stronger_opener"):
                        finish.assert_called_once()
                    else:
                        finish.assert_not_called()
                        risk.assert_not_called()
                        cover.assert_not_called()
                        self.assertEqual(5,remaining[1])
                    if scenario in ("old_midpoint","no_field","out_of_range"):
                        cache.GetAllPathableTiles.assert_not_called()
                        cache.BuildPathToTile.assert_not_called()
                    if scenario == "no_retained_lane":
                        self.assertIn(path[-1],[call.args[0] for call in self.weapon_sight.call_args_list])
                    if scenario == "los_exhausted":
                        self.assertEqual(0,remaining[2])
                        self.assertIn("short_partner_gate=los_budget short_partner_certainty=unverified", chosen[4])
                        self.assertIn(".los_budget", chosen[4])

    def test_e2e_move_estimate_splits_pair_outside_the_ordinary_mover(self):
        """Compare a D1-shaped independent pair through actual selection and retry gates."""
        for scenario, gate in (("rifle", "selected"), ("long_watch", "selected"),
                               ("no_split", "pair_splitting_endpoint_not_sampled"),
                               ("hazard", "path_traversal"), ("lost_lane", "partner_retained_action_not_observed"),
                               ("missing_cache", "weapon_options_unconfirmed"),
                               ("unusable", "partner_post_blue_option_not_observed"),
                               ("no_los", "los_budget"), ("endpoint_budget", "los_budget"),
                               ("cached_budget", "selected"),
                               ("stronger_opener", "comparison_rank")):
            with self.subTest(scenario=scenario):
                self.setUp()
                proposals, _, remaining, observation, path = self.short_preparation_scan(
                    True, 45, include_short=False, poison_caster=Tile(1500))
                opener, _, _, shooter = proposals
                opener.path = UCArray(map(Tile, range(0, 673, 96)))
                if scenario == "stronger_opener":
                    opener.score = 80
                self.history.objects[101].GetMyTemplate.return_value.AbilityCosts = UCArray([self.poison_action_cost()])
                for proposal in proposals:
                    proposal.unit.GetItemInSlot = lambda _: None
                # The opener is a tempting but irrelevant moving partner for the sniper.
                self.install_primary(opener.unit, 1)
                self.install_primary(shooter.unit, 2, reaction=scenario == "long_watch")
                self.install_primary(self.preparer, 1)
                self.assertEqual(5, remaining[1])
                envelopes = UCArray()
                self.assertTrue(self.helpers["CollectPoisonEnvelopes"](
                    self.opener, self.history.index, self.refs, envelopes, True))
                share = self.helpers["SharesPoisonField"]
                self.assertFalse(share(shooter.unit.TileLocation, self.preparer.TileLocation, envelopes))
                self.assertTrue(share(shooter.unit.TileLocation, self.preparer.TileLocation, envelopes, True))
                self.assertTrue(share(shooter.unit.TileLocation, opener.unit.TileLocation, envelopes, True))
                self.assertFalse(share(shooter.unit.TileLocation, opener.path[-1], envelopes, True))
                if scenario == "lost_lane":
                    self.blocked_weapon_positions.add(path[-1])
                if scenario == "missing_cache":
                    del self.weapon_caches[self.preparer.ObjectID]
                if scenario == "unusable":
                    self.weapon_caches[self.preparer.ObjectID][0].AvailableCode = "AA_CannotAfford_AmmoCost"
                # Two distinct current tiles plus one endpoint. The old fourth
                # lookup for the same mover in another role is now shared.
                budgets = {"no_los": 0, "endpoint_budget": 3, "cached_budget": 4}
                if scenario in budgets:
                    remaining[2] = budgets[scenario]
                endpoints = [Tile(-288), path[-1]] if scenario != "no_split" else [Tile(-288)]
                find, cache = self.short_search_reader(path, endpoints,
                    path_hazards=[path[1]] if scenario == "hazard" else [])
                finish, _, _ = self.finish_budget_reader()
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    run_rejected=False, budget_observation=observation, short_search=find)
                find.assert_called_once()
                self.assertIn(f"short_partner_gate={gate}", chosen[4])
                evidence = self.chosen_record(chosen, remaining)[0]
                if scenario == "no_los":
                    self.assertNotIn("short_weapon_", evidence)
                    self.assertNotIn("short_partner_scope=", evidence)
                    self.weapon_sight.assert_not_called()
                else:
                    self.assertIn("short_partner_scope=caster_move_estimate", evidence)
                    partner_read = {"missing_cache": "cache_unavailable", "unusable": "no_supported_option"}
                    fixed = "s13.lost"
                    if scenario == "long_watch":
                        fixed += ".refs2.cache1.input1.ready1.check1.prefix1.find0.los1"
                    self.assertIn(fixed + "/m12." + partner_read.get(scenario, "retained"), evidence)
                if scenario in ("no_los", "unusable", "missing_cache", "no_split", "hazard"):
                    self.assertNotIn("short_weapon_endpoint=", evidence)
                else:
                    endpoint = {"endpoint_budget": "los_budget", "lost_lane": "lane_unconfirmed"}
                    self.assertIn("short_weapon_endpoint=m12." + endpoint.get(scenario, "retained"), evidence)
                if scenario in ("no_los", "endpoint_budget"):
                    self.assertEqual(0, remaining[2])
                    self.assertIn("short_partner_certainty=unverified", evidence)
                self.assertEqual(["standard", "standard"], shooter.unit.ActionPoints)
                self.assertEqual(["standard", "standard"], self.preparer.ActionPoints)
                self.assertEqual(Tile(-192), self.preparer.TileLocation)
                if scenario == "cached_budget":
                    self.assertEqual((3, 1), (self.weapon_sight.call_count, remaining[2]))
                if scenario in ("rifle", "long_watch", "cached_budget", "stronger_opener"):
                    cache.BuildPathToTile.assert_called_once()
                    finish.assert_called_once()
                    self.assertIn("short_partner_shooter=13", chosen[4])
                    self.assertIn("pairs_current=3 pairs_opening=1 pairs_prepared=1", chosen[4])
                    self.assertIn("pairs_after_both=0", chosen[4])
                    self.assertEqual(0, remaining[1])
                else:
                    finish.assert_not_called()
                    self.assertEqual(5, remaining[1])
                if scenario in ("rifle", "long_watch", "cached_budget"):
                    self.assertEqual((self.preparer, path, 45, False), chosen[:4])
                else:
                    self.assertEqual((self.opener, opener.path, opener.score, False), chosen[:4])
                if scenario in ("no_split", "unusable", "missing_cache", "no_los"):
                    cache.BuildPathToTile.assert_not_called()

    def test_short_preparation_decision_gate_distinguishes_budget_and_policy(self):
        """Keep the D1-shaped opening when policy or residual budget stops the search before sampling."""
        for gate in ("search_budget", "reload_priority", "context_not_qualified"):
            with self.subTest(gate=gate):
                self.setUp()
                proposals, _, remaining, observation, _ = self.short_preparation_scan(True, 84, include_short=False)
                if gate == "search_budget":
                    remaining[1] = 0
                search = Mock(side_effect=AssertionError("no short search authorized"))
                before = remaining[:]
                chosen, _ = self.controller(proposals, budget_remaining=remaining, run_rejected=False,
                    budget_observation=observation, short_search=search, ready=gate == "context_not_qualified",
                    priority_veto=gate == "reload_priority")
                self.assertEqual((self.opener, proposals[0].path, 80), chosen[:3])
                self.assertEqual(before, remaining)
                self.assertIn(f"short_partner_gate={gate} short_partner_certainty=observed", chosen[4])
                self.assertNotIn("short_partner_endpoints_checked=", chosen[4])
                search.assert_not_called()

    def test_shared_field_through_opening_checks_only_the_member_who_moves(self):
        """Either member may split the pair, while a third opener cannot change it."""
        self.short_search_reader(self.preparation, [])
        share = self.helpers["SharesFieldThroughOpening"]
        first = NS(UnitID=13, Tile=Tile(0))
        second = NS(UnitID=12, Tile=Tile(96))
        poison = [NS(CasterMeters=Vector(0), RadiusMeters=4, ThrowMeters=20)]
        for mover in (12, 13):
            self.assertFalse(share(first, second, mover, Tile(768), poison, False))
            self.assertTrue(share(first, second, mover, Tile(192), poison, False))
        self.assertTrue(share(first, second, 11, Tile(768), poison, False))
        self.assertFalse(share(first, first, 11, Tile(768), poison, False))
        self.assertFalse(share(first, second, 11, Tile(768), [], False))

    def test_short_preparation_pair_reports_the_failed_weapon_or_pair_gate(self):
        """Use exactly two known positions to exercise the pair-search prerequisites independently."""
        self.short_search_reader(self.preparation, [])
        pair = self.helpers["CollectShortPreparationPairs"]
        self.install_primary(self.opener, cost=1)
        self.install_primary(self.preparer, cost=1)
        positions = UCArray(NS(UnitID=unit.ObjectID, Tile=unit.TileLocation)
                            for unit in (self.opener, self.preparer))
        poison = [NS(CasterMeters=Vector(0), RadiusMeters=4, ThrowMeters=20)]

        def read_field(envelopes=poison):
            """Read the actual pair function with ample LOS and the same two units."""
            pairs, movers = UCArray(), UCArray()
            found, _, gate, _ = pair(self.opener, self.opener.TileLocation, positions, envelopes,
                                    self.refs, 64, pairs, movers, "", "")
            return found, pairs, movers, gate

        self.assertEqual("shared_pair_not_observed", read_field([])[-1])
        self.legal_move = False
        self.assertEqual("partner_blue_not_observed", read_field()[-1])
        self.legal_move = True
        self.assertEqual("shooter_ap_loss_not_observed", read_field()[-1])
        self.install_primary(self.opener, cost=2)
        self.blocked_weapon_positions.add(self.opener.TileLocation)
        self.assertEqual("shooter_lane_unconfirmed", read_field()[-1])
        self.blocked_weapon_positions.clear()
        found, pairs, movers, _ = read_field()
        self.assertTrue(found)
        self.assertEqual([self.preparer.ObjectID], movers)
        self.assertEqual([(self.opener.ObjectID, self.preparer.ObjectID)],
                         [(entry.Shooter.UnitID, entry.MoverID) for entry in pairs])
        self.install_primary(self.preparer, cost=2)
        self.assertEqual("partner_action_loss", read_field()[-1])

    def test_short_preparation_terminal_reason_and_certainty(self):
        """Resolve one first failure and preserve the distinction between absent and empty samples."""
        outcome = self.helpers["ShortPreparationOutcome"]
        describe = self.helpers["DescribeShortPreparation"]
        for args, gate in (
                (("not_attempted", 2, False, False, 0, ""), "retry_score"),
                (("not_attempted", 30, False, False, 0, ""), "retry_visit_policy"),
                (("budget", 30, False, False, 0, ""), "retry_budget"),
                (("clear", 30, False, False, 0, ""), "final_visit_policy"),
                (("clear", 30, True, False, 1, "detonation_risk_increase"), "alternate_ranked_first"),
                (("clear", 30, True, False, 0, "detonation_risk_increase"), "detonation_risk_increase"),
                (("clear", 30, True, False, 0, "native_blue_unavailable"), "native_blue_unavailable")):
            self.assertEqual(gate, outcome(*args))
        self.assertEqual("short_partner_gate=path_concealment_native_los_budget short_partner_certainty=unverified",
                         describe("path_concealment_native_los_budget", -1))
        self.assertEqual("short_partner_gate=endpoint_rank short_partner_certainty=sampled short_partner_endpoints_checked=0",
                         describe("endpoint_rank", 0))

    def test_share_field_and_blue_eligibility(self):
        """Check pair geometry and native move eligibility independently of path rank."""
        envelope = NS(CasterMeters=Vector(0), RadiusMeters=4, ThrowMeters=20)
        share = self.helpers["SharesPoisonField"]
        self.assertTrue(share(Tile(0), Tile(96), [envelope]))
        self.assertFalse(share(Tile(0), Tile(576), [envelope]))
        self.assertFalse(share(Tile(0), Tile(96), []))
        can_move = self.helpers["CanPrepareWithBlue"]
        self.assertTrue(can_move(self.opener, self.preparer))
        self.assertFalse(can_move(self.opener, None))
        self.preparer.NumActionPointsForMoving = lambda: 1
        self.assertFalse(can_move(self.opener, self.preparer))

    def test_e2e_short_preparation_after_risky_first_capture(self):
        """A later route can reach actual comparison within five shared tiles given Clear proof."""
        for final_tiles, clear_contact, opening_gain, opening_score in (
                (5, True, 45, 41), (5, True, 84, 80), (0, True, 45, 41), (5, False, 45, 41)):
            with self.subTest(final_tiles=final_tiles, clear_contact=clear_contact,
                              opening_score=opening_score):
                self.setUp()
                proposals, records, remaining, observation, short_path = self.short_preparation_scan(
                    clear_contact, opening_gain)
                opener, central, preparer, partner = proposals
                self.assertEqual((opening_score, 0), (opener.score, opener.ticket))
                self.assertEqual((14, -1, 0, "decision_budget"), records[1][:4])
                self.assertEqual([], central.budget_preparation[0])
                self.assertEqual((12, -1, 0, "decision_budget"), records[2][:4])
                self.assertEqual((short_path, 32, 5000), tuple(preparer.budget_preparation))
                self.assertFalse(partner.found)
                self.assertEqual("source=local unit=14 steps=7 outcome=risk_rejected", observation)
                self.assertEqual(5, remaining[1])
                # Model an exhausted shared allowance at the final retry boundary.
                remaining[1] = final_tiles
                before = remaining[:]
                finish, risk, cover = self.finish_budget_reader()
                compare = Mock(wraps=self.helpers["ComparePreparation"])
                self.helpers["ComparePreparation"] = compare
                markers = []
                chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                    run_rejected=False, budget_observation=observation, capture_markers=markers)
                self.assertEqual([("aoe_retry_capture", observation)], markers)
                finish.assert_called_once()
                self.assertEqual(0, remaining[1])
                if final_tiles and clear_contact:
                    self.assertEqual([0], [result[0] for result in finish.observations])
                    compare.assert_called_once()
                    args = compare.call_args.args
                    self.assertEqual((self.opener, opener.path, opening_score,
                                      self.preparer, short_path, 32), args[:6])
                    self.assertEqual(5 * len(self.refs), before[0] - remaining[0])
                    self.assertEqual(5, cover.call_count)
                    if opening_score == 80:
                        self.assertEqual((self.opener, opener.path, 80, False), chosen[:4])
                        self.assertIn("aoe_preparation=no_competitive_reduction", chosen[4])
                    else:
                        self.assertEqual((self.preparer, short_path, 45, False), chosen[:4])
                    self.assertIn("pairs_current=3 pairs_opening=3 pairs_prepared=2", chosen[4])
                    self.assertIn("aoe_retry_stage=clear aoe_retry_steps=5 aoe_retry_tiles_before=5", chosen[4])
                    envelopes = UCArray()
                    self.assertTrue(self.helpers["CollectPoisonEnvelopes"](
                        self.opener, self.history.index, self.refs, envelopes))
                    pair = UCArray([NS(UnitID=unit.ObjectID, Tile=unit.TileLocation)
                                    for unit in (self.preparer, partner.unit)])
                    count_pairs = self.helpers["CountPotentialPairs"]
                    self.assertEqual(1, count_pairs(pair, envelopes, 0, self.preparer.TileLocation))
                    self.assertEqual(0, count_pairs(pair, envelopes, self.preparer.ObjectID, short_path[-1]))
                    blue_points = UCArray()
                    self.assertTrue(self.read_blue_points(self.preparer, blue_points))
                    self.assertEqual(["standard"], blue_points)
                    self.assertEqual(2, self.preparer.NumActionPoints())
                else:
                    compare.assert_not_called()
                    cover.assert_not_called()
                    risk.assert_not_called()
                    self.assertEqual((self.opener, opener.path, opening_score, False), chosen[:4])
                    stage = "contact_rejected" if final_tiles else "budget"
                    self.assertIn(f"aoe_retry_stage={stage}", chosen[4])
                    self.assertEqual([(-1, "native_peek_unverified")] if final_tiles else [],
                                     [(result[0], result[-1]) for result in finish.observations])
                    if not final_tiles:
                        self.assertEqual(before, remaining)

    def test_budget_retry_capture_contract(self):
        """Retain solely a zero-work, locally skipped, eligible first blue."""
        source=previous.MISSION.read_text(encoding="utf-8-sig")
        run=previous.compile_fragment("CanRetainBudgetPreparation",
            "bCollect,bSingleBlue,bPriority,PathLength,ContactStatus,ContactReason,RemainingTiles,RemainingPairs,RemainingLOS",
            function_body(source,"CanRetainBudgetPreparation"),{})
        base=[True,True,True,11,-1,"decision_budget",9,100,100]
        self.assertTrue(run(*base))
        for index,value in ((0,False),(1,False),(2,False),(3,1),(3,65),(4,0),(4,1),
                            (5,"detector_pair_budget"),(5,"native_peek_unverified"),
                            (6,10),(7,0),(8,0)):
            with self.subTest(index=index,value=value):
                changed=base[:]
                changed[index]=value
                self.assertFalse(run(*changed))

    def test_budget_preparation_observation_requires_first_actual_skip(self):
        """Only one genuine first-blue decision-budget result can supply a capture record."""
        source = previous.MISSION.read_text(encoding="utf-8-sig")
        observe = previous.compile_fragment("ShouldObserveBudgetPreparation",
            "Previous,bSingleBlue,ContactStatus,ContactReason",
            function_body(source, "ShouldObserveBudgetPreparation"), {})
        self.assertTrue(observe("", True, -1, "decision_budget"))
        for args in (("saved", True, -1, "decision_budget"), ("", False, -1, "decision_budget"),
                     ("", True, 0, "decision_budget"), ("", True, -1, "detector_pair_budget")):
            with self.subTest(args=args):
                self.assertFalse(observe(*args))

    def test_budget_preparation_capture_outcomes_and_format(self):
        """Names follow the observed gate order and report the path's actual step count."""
        source = previous.MISSION.read_text(encoding="utf-8-sig")
        outcome = previous.compile_fragment("BudgetPreparationCaptureOutcome",
            "bSlotTaken,bRiskRejected,bCollect,bEligible,bRetained",
            function_body(source, "BudgetPreparationCaptureOutcome"), {})
        format_capture = previous.compile_fragment("DescribeBudgetPreparationCapture",
            "Source,UnitID,PathLength,Outcome", function_body(source, "DescribeBudgetPreparationCapture"), {})
        for flags, reason in (
                ((True, True, False, False, True), "slot_taken"),
                ((False, True, False, False, False), "risk_rejected"),
                ((False, False, False, False, False), "collection_disabled"),
                ((False, False, True, False, False), "budget_ineligible"),
                ((False, False, True, True, False), "score_rejected"),
                ((False, False, True, True, True), "retained"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(reason, outcome(*flags))
                self.assertEqual(f"source=prefix unit=42 steps=5 outcome={reason}",
                                 format_capture("prefix", 42, 6, reason))

    def test_e2e_capture_marker_reports_first_budget_gate_without_changing_decision(self):
        """Actual route, retry and controller paths agree with observation disabled or enabled."""
        for enabled, cover, expected in ((False, 0, "collection_disabled"),
                                         (True, 2, "risk_rejected"), (True, 0, "retained")):
            with self.subTest(expected=expected):
                runs = []
                for observe in (False, True):
                    self.setUp()
                    self.preparer.GetMyTemplate.return_value.bCanTakeCover = True
                    observation, markers = [], []
                    proposals, records, native_paths, remaining, _ = self.budget_proposals(
                        mode="local_penalty", enabled=enabled, cover_risk=cover,
                        budget_observation=observation, observe_budget=observe)
                    self.assertEqual((-1, 0, "decision_budget"), records[-1][1:4])
                    self.assertEqual(0, records[-1][5])
                    finish, _, _ = self.finish_budget_reader()
                    chosen, _ = self.controller(proposals, finish_budget=finish, budget_remaining=remaining,
                        run_rejected=False, budget_observation=observation[0], capture_markers=markers)
                    self.assertEqual(1 if expected == "retained" else 0, finish.call_count)
                    self.assertEqual([("aoe_retry_capture", f"source=local unit=12 steps=10 outcome={expected}")]
                                     if observe else [], markers)
                    runs.append((chosen[0].ObjectID, list(chosen[1]), chosen[2:],
                                 remaining, records, native_paths, list(finish.observations)))
                self.assertEqual(runs[0], runs[1])

    def test_e2e_first_prefix_capture_record_survives_later_saved_path(self):
        """The same decision can keep its first witness while a later capture succeeds."""
        observation = []
        proposals, records, _, _, _ = self.budget_proposals(enabled=False, budget_observation=observation)
        first = "source=prefix unit=12 steps=10 outcome=collection_disabled"
        self.assertEqual([first], observation)
        self.assertEqual((-1, 0, "decision_budget"), records[-1][1:4])
        self.assertEqual([], proposals[1].budget_preparation[0])
        self.setUp()
        proposals, _, _, _, path = self.budget_proposals(mode="local_penalty", budget_observation=observation)
        self.assertEqual(path, proposals[1].budget_preparation[0])
        self.assertEqual([first], observation)

    def test_e2e_finish_one_budget_skipped_blue_only_after_ordinary_competition(self):
        """Normal proposals, real assessor, remaining shared work, actual comparison and recorder."""
        for enabled in (False,True):
            with self.subTest(enabled=enabled):
                self.setUp()
                proposals,records,path_calls,remaining,path=self.budget_proposals(enabled=enabled)
                self.assertEqual((11,480,41),(proposals[0].unit.ObjectID,proposals[0].path[-1],proposals[0].score))
                self.assertEqual((-1,0,"decision_budget"),records[-1][1:4])
                self.assertEqual(0,records[-1][5])
                self.assertEqual(9,records[-1][7])
                self.assertEqual([self.opening[-1]],path_calls)
                self.assertEqual(19,remaining[1])
                self.assertEqual(0,proposals[1].ticket)
                if enabled:
                    self.assertEqual((list(path),33,5000),
                        (list(proposals[1].budget_preparation[0]),*proposals[1].budget_preparation[1:]))
                else:
                    self.assertEqual([],proposals[1].budget_preparation[0])
                finish,risk,cover=self.finish_budget_reader()
                before=remaining[:]
                pair_before=self.route.fixture.pair_reads
                los_before=self.route.fixture.los_reads
                chosen,_=self.controller(proposals,finish_budget=finish,budget_remaining=remaining,run_rejected=False)
                logs=self.chosen_record(chosen,remaining)
                self.assertEqual(1,len(logs))
                if enabled:
                    self.assertEqual((12,path[-1],46,False),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
                    self.assertTrue(chosen[-1])
                    finish.assert_called_once()
                    self.assertEqual(0,finish.observations[0][0])
                    self.assertEqual(10,before[1]-remaining[1])
                    self.assertEqual(80,before[0]-remaining[0])
                    self.assertEqual(10,before[3]-remaining[3])
                    self.assertEqual(11,risk.call_count)
                    self.assertEqual(10,cover.call_count)
                    self.assertIn("aoe_preparation=prepared",chosen[4])
                    self.assertIn("route_source=budget_preparation",logs[0])
                    self.assertIn("aoe_retry_stage=clear aoe_retry_steps=10 aoe_retry_tiles_before=19",logs[0])
                    self.assertIn("global_tiles_left=9",logs[0])
                else:
                    self.assertEqual((11,480,41),(chosen[0].ObjectID,chosen[1][-1],chosen[2]))
                    self.assertFalse(chosen[-1])
                    finish.assert_not_called()
                    self.assertEqual(before,remaining)
                    self.assertIn("aoe_retry_stage=not_retained aoe_retry_steps=0 aoe_retry_tiles_before=19",logs[0])
                self.assertEqual(before[0]-remaining[0],self.route.fixture.pair_reads-pair_before)
                self.assertEqual(before[2]-remaining[2],self.route.fixture.los_reads-los_before)
                self.assertEqual(2,self.preparer.NumActionPoints())

    def test_e2e_local_budget_skipped_blue_keeps_original_ordinary_score(self):
        """A fully gated local native path uses its original Clear rank, not a bonus."""
        proposals,records,paths,remaining,path=self.budget_proposals(mode="local")
        self.assertEqual((-1,0,"decision_budget"),records[-1][1:4])
        self.assertEqual((True,32,0),(proposals[1].found,proposals[1].score,proposals[1].ticket))
        self.assertEqual((list(path),40,5000),
                         (list(proposals[1].budget_preparation[0]),*proposals[1].budget_preparation[1:]))
        self.assertEqual([self.opening[-1],path[-1]],paths)
        finish,risk,cover=self.finish_budget_reader()
        chosen,_=self.controller(proposals,finish_budget=finish,budget_remaining=remaining,run_rejected=False)
        self.assertEqual((12,path[-1],53,False),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
        self.assertIn("ordinary_score=40",chosen[4])
        self.assertEqual(0,finish.observations[0][0])
        finish.assert_called_once()
        self.assertEqual(10,cover.call_count)

    def test_e2e_unknown_penalty_leaves_one_local_preparation_for_shared_retry(self):
        """Ordinary ranking keeps the Unknown penalty, while the verified retry uses a Clear score."""
        ordinary = []
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.setUp()
                proposals,records,paths,remaining,path=self.budget_proposals(mode="local_penalty",enabled=enabled)
                local=proposals[1]
                self.assertEqual((-1,0,"decision_budget"),records[-1][1:4])
                self.assertEqual(0,records[-1][5])
                self.assertEqual([self.opening[-1],path[-1]],paths)
                ordinary.append((local.found,list(local.path),local.score,local.ticket,local.evidence,
                                 list(records),remaining[:]))
                finish,_,_=self.finish_budget_reader()
                before=remaining[:]
                chosen,_=self.controller(proposals,finish_budget=finish,budget_remaining=remaining,run_rejected=False)
                if enabled:
                    self.assertEqual((list(path),32,5000),
                                     (list(local.budget_preparation[0]),*local.budget_preparation[1:]))
                    self.assertEqual((12,path[-1],45,False),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
                    self.assertEqual([0],[sample[0] for sample in finish.observations])
                    self.assertEqual(10,before[1]-remaining[1])
                    self.assertIn("aoe_retry_stage=clear",chosen[4])
                else:
                    self.assertEqual([],local.budget_preparation[0])
                    self.assertEqual((11,480,41),(chosen[0].ObjectID,chosen[1][-1],chosen[2]))
                    self.assertEqual(before,remaining)
                    finish.assert_not_called()
        self.assertEqual(ordinary[0],ordinary[1])

    def test_e2e_local_preparation_leaves_ordinary_choice_when_shared_tiles_run_out(self):
        """A captured route exceeding the remaining shared quota cannot start contact work."""
        proposals,_,_,remaining,path=self.budget_proposals(mode="local_penalty")
        self.assertEqual(path,proposals[1].budget_preparation[0])
        remaining[1]=path.Length-2
        before=remaining[:]
        finish,risk,cover=self.finish_budget_reader()
        chosen,_=self.controller(proposals,finish_budget=finish,budget_remaining=remaining,run_rejected=False)
        self.assertEqual((11,480,41),(chosen[0].ObjectID,chosen[1][-1],chosen[2]))
        self.assertEqual(before,remaining)
        self.assertEqual([],finish.observations)
        risk.assert_not_called()
        cover.assert_not_called()
        self.assertIn("aoe_retry_stage=budget",chosen[4])

    def test_local_capture_requires_existing_path_and_risk_gates(self):
        """Rejected native path/endpoint/hazard/cover or low gain cannot be rescued."""
        unit=self.preparer
        path=UCArray([Tile(96-i*96) for i in range(11)])
        for kwargs in (dict(rejected=(path[-1],)),dict(visited=((unit.ObjectID,path[-1]),)),
                       dict(hazards=(path[2],)),dict(cover_risk=2),dict(local_gain=4),
                       dict(single=False),dict(prioritize=False)):
            with self.subTest(kwargs=kwargs):
                captured=[]
                options=dict(local_gain=20)
                options.update(kwargs)
                unit.GetMyTemplate.return_value.bCanTakeCover=True
                self.route.choose_route(unit,UCArray(),[path],[1024,9,512],[],
                                        budget_candidate=captured,**options)
                self.assertEqual([],captured[0])

    def test_retry_failure_and_final_context_vetoes_leave_ordinary_opener(self):
        """No proof or improvement cannot change the selected ordinary action."""
        expected_stages = {
            "caution": "contact_rejected",
            "unknown": "contact_rejected",
            "no_gain": "clear",
            "no_poison": "clear",
            "cover": "explosive_rejected",
            "exposure": "exposure_rejected",
            "history_changed": "history_changed",
            "tiles": "budget",
            "pairs": "budget",
            "los": "budget",
            "tempo_cover": "budget",
            "combat": None,
            "patrol": None,
            "urgent": None,
            "ready": None,
            "already": None,
            "priority_veto": "not_attempted",
        }
        for mode, stage in expected_stages.items():
            with self.subTest(mode=mode):
                self.setUp()
                proposals,_,_,remaining,path=self.budget_proposals(
                    mode=mode if mode in ("caution","unknown") else "clear")
                finish,risk,cover=self.finish_budget_reader()
                if mode=="no_gain":
                    self.facts.weapon.iRadius=8
                    self.facts.weapon.iRange=30
                elif mode=="no_poison":
                    self.facts.weapon.iRadius=0
                elif mode=="cover":
                    cover.return_value=1
                elif mode=="exposure":
                    risk.side_effect=lambda _,tile,*__:0 if tile==self.preparer.TileLocation else 4
                elif mode=="history_changed":
                    def advance_history(*_):
                        """Simulate a newer frame during the final full-route check."""
                        self.history.index+=1
                        return 0
                    cover.side_effect=advance_history
                elif mode=="tiles":
                    remaining[1]=9
                elif mode=="pairs":
                    remaining[0]=79
                elif mode=="los":
                    remaining[2]=0
                elif mode=="tempo_cover":
                    remaining[3]=9
                elif mode=="urgent":
                    self.urgent=True
                before=remaining[:]
                chosen,_=self.controller(proposals,finish_budget=finish,budget_remaining=remaining,
                    threats=mode=="combat",patrol=mode=="patrol",ready=mode=="ready",
                    already=mode=="already",priority_veto=mode=="priority_veto",run_rejected=False)
                self.assertEqual((11,480,41),(chosen[0].ObjectID,chosen[1][-1],chosen[2]))
                self.assertEqual(mode=="already",chosen[-1])
                self.assertTrue(all(0<=left<=old for left,old in zip(remaining,before)))
                logs=self.chosen_record(chosen,remaining)
                self.assertEqual(1,len(logs))
                if stage is None:
                    self.assertNotIn("aoe_retry_stage=",logs[0])
                else:
                    self.assertIn(
                        f"aoe_retry_stage={stage} aoe_retry_steps=10 aoe_retry_tiles_before={before[1]}",
                        logs[0],
                    )
                if mode in ("combat","patrol","urgent","ready","already","priority_veto"):
                    finish.assert_not_called()
                    self.assertEqual(before,remaining)
                else:
                    finish.assert_called_once()
                if mode=="no_gain":
                    self.assertIn("aoe_preparation=no_competitive_reduction",chosen[4])
                if mode=="no_poison":
                    self.assertIn("aoe_preparation=no_confirmed_persistent_poison",chosen[4])
                if mode in ("caution","unknown"):
                    self.assertEqual(1 if mode=="caution" else -1,finish.observations[0][0])
                    risk.assert_not_called()
                    cover.assert_not_called()
                if mode in ("tiles","pairs","los","tempo_cover"):
                    self.assertEqual(before,remaining)
                    risk.assert_not_called()
                    cover.assert_not_called()

    def test_retry_reports_invalid_context_before_reading_exposure(self):
        """A stale snapshot leaves all allowances intact and returns its own stage."""
        _,_,_,remaining,path=self.budget_proposals()
        finish,risk,cover=self.finish_budget_reader()
        result=finish(self.preparer,path,self.refs,UCArray(),True,"snapshot",
                      self.history.index-1,*remaining,"old evidence","old stage")
        self.assertEqual((False,*remaining,"","invalid_context"),result)
        self.assertEqual([],finish.observations)
        risk.assert_not_called()
        cover.assert_not_called()

    def observed_route(self,unit,prefix,candidates,gains,remaining,tempo,single,priority,enabled,checks):
        """Join real prefix/local flow to the existing one-candidate controller input."""
        records,evidence,deferred,trace,path_calls=[],[],[],[],[]
        found,path,score,routine,ticket=self.route.choose_route(
            unit,prefix,candidates,remaining,records,gains=gains,tempo=tempo,
            evidence=evidence,deferred=deferred,prep_trace=trace,path_checks=path_calls,
            prioritize=priority,single=single,trace_enabled=enabled,blue_checks=checks)
        return NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                  evidence=evidence[0],deferred=deferred[0],deferred_score=deferred[1],
                  deferred_evidence=evidence[1],prep_trace=trace[0]),records,path_calls

    def chosen_record(self,chosen,remaining):
        """Existing dispatch description and actual ChosenMove record, no new event."""
        from test_no_plan_move_scan_v54 import NoPlanMoveScanTests
        body=function_body(previous.CONTROLLER.read_text(encoding="utf-8-sig"),"BuildDispatchedMissionContact")
        dispatch=previous.compile_fragment("BuildDispatchedMissionContact",
            "UnitState,Path,Evidence,RemainingTiles,RemainingPairs,RemainingLOS",body,
            dict(XCOMHISTORY=NS(GetCurrentHistoryIndex=lambda:self.history.index),Log=lambda:None))
        detail=dispatch(chosen[0],chosen[1],chosen[4],remaining[1],remaining[0],remaining[2])
        _, logs, recorder = NoPlanMoveScanTests().recorder(5)
        recorder.update(PreparedChoiceFields="|kind=move|fixture=true", PreparedMoveUnitID=chosen[0].ObjectID)
        recorder["ChosenMove"](chosen[0], chosen[1], chosen[2], True, "mission", detail)
        return logs

    def test_e2e_same_soldier_checked_clear_displaced_without_tactical_change(self):
        """Actual first-blue entry, Clear27 -> Caution30, ordinary scores 47/50."""
        from test_reload_reserve_v58 import ReloadReserveTests
        clear=UCArray([Tile(x) for x in (0,-96,-192,-288,-384,-480,-576)])
        observations=[]
        for enabled in (False,True):
            self.setUp()
            entry=ReloadReserveTests()
            entry.setUp()
            unit,_,_=entry.install(self.opener.ObjectID)
            unit.TileLocation=Tile(0)
            tempo=entry.tempo_fixture(unit.ObjectID)
            tempo.RecordAccepted(unit.ObjectID,clear[-1],unit.TileLocation,5000,1,False)
            single,priority=self.normal_entry(unit,tempo,entry)
            checks,risk,cover,cover_left=self.actual_blue_checks()
            remaining=[1024,128,512]
            proposal,records,paths=self.observed_route(unit,self.opening[:-1],
                [clear,self.opening],{clear[-1]:55,self.opening[-1]:54},
                remaining,tempo,single,priority,enabled,checks)
            self.assertEqual((True,480,50,0),(proposal.found,proposal.path[-1],proposal.score,proposal.ticket))
            self.assertEqual([1,0,1],[r[1] for r in records])
            self.assertEqual([clear[-1],self.opening[-1]],paths)
            endpoint_reads=[]
            chosen,_=self.controller([proposal],trace_enabled=enabled,endpoint_reads=endpoint_reads)
            self.assertEqual((unit.ObjectID,480,50,False),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
            self.assertEqual(["standard","standard"],unit.ActionPoints)
            logs=self.chosen_record(chosen,remaining)
            self.assertEqual(1,len(logs))
            self.assertIn("|event=chosen|",logs[0])
            if enabled:
                self.assertEqual((3,unit.ObjectID,47),(proposal.prep_trace.Rank,proposal.prep_trace.UnitID,
                                 proposal.prep_trace.Score))
                self.assertIn("aoe_alt_state=checked_clear aoe_alt_stage=local_rank_replaced",logs[0])
                self.assertIn("aoe_alt_score=47",logs[0])
                self.assertIn("aoe_preparation=no_clear_blue_alternative",logs[0])
            else:
                self.assertNotIn("aoe_alt_state",logs[0])
            observations.append((list(chosen[1]),chosen[2],list(unit.ActionPoints),remaining[:],
                records,paths,endpoint_reads,risk.call_count,cover.call_count,cover_left[:],len(logs)))
        self.assertEqual(*observations)

    def test_e2e_budget_unknown_and_prefix_early_return_not_clear(self):
        """Ordinary first-blue entry with no extra inspection or inferred alternative."""
        from test_reload_reserve_v58 import ReloadReserveTests
        for mode in ("budget","prefix"):
            with self.subTest(mode=mode):
                self.setUp()
                entry=ReloadReserveTests()
                entry.setUp()
                unit,_,_=entry.install(self.preparer.ObjectID)
                unit.TileLocation=Tile(96)
                tempo=entry.tempo_fixture(unit.ObjectID)
                single,priority=self.normal_entry(unit,tempo,entry)
                proposals,_,_=self.proposals()
                opener=proposals[0]
                states=[]
                for enabled in (False,True):
                    checks,risk,cover,cover_left=self.actual_blue_checks()
                    if mode=="prefix":
                        # Clear contact alone is not full-blue proof: this existing
                        # exposure gate fails, and the legal prefix still returns.
                        risk.return_value=5
                    remaining=[1 if mode=="budget" else 1024,128,512]
                    alternative,records,paths=self.observed_route(unit,self.preparation,
                        [UCArray([Tile(96),Tile(-96)])],{Tile(-96):60},remaining,
                        tempo,single,priority,enabled,checks)
                    self.assertTrue(alternative.found)
                    self.assertEqual(0,alternative.ticket)
                    chosen,_=self.controller([opener,alternative],trace_enabled=enabled)
                    self.assertEqual((11,480,41),(chosen[0].ObjectID,chosen[1][-1],chosen[2]))
                    logs=self.chosen_record(chosen,remaining)
                    self.assertEqual(1,len(logs))
                    if enabled:
                        if mode=="budget":
                            self.assertEqual(2,alternative.prep_trace.Rank)
                            self.assertIn("aoe_alt_state=budget_unknown",logs[0])
                            self.assertEqual(-1,records[0][1])
                        else:
                            self.assertEqual(1,alternative.prep_trace.Rank)
                            self.assertIn("aoe_alt_stage=prefix_early_return",logs[0])
                            self.assertEqual(1,len(records))
                            self.assertEqual([],paths)
                        self.assertNotIn("aoe_alt_score",logs[0])
                    states.append((list(alternative.path),alternative.score,list(chosen[1]),chosen[2],
                        remaining[:],records,paths,risk.call_count,cover.call_count,cover_left[:],len(logs)))
                self.assertEqual(*states)
                self.assertEqual(["standard","standard"],unit.ActionPoints)

    def test_e2e_deferred_prefix_tie_reports_checked_clear_without_new_work(self):
        """Actual first-blue entry, equal ordinary score and competing Caution chosen record."""
        from test_reload_reserve_v58 import ReloadReserveTests
        observations=[]
        for enabled in (False,True):
            self.setUp()
            entry=ReloadReserveTests()
            entry.setUp()
            unit,_,_=entry.install(self.preparer.ObjectID)
            unit.TileLocation=Tile(0)
            unit.GetMyTemplate=lambda:NS(bCanTakeCover=True)
            tempo=entry.tempo_fixture(unit.ObjectID)
            single,priority=self.normal_entry(unit,tempo,entry)
            proposals,_,_=self.proposals()
            opener=proposals[0]
            prefix=UCArray([Tile(-100*i) for i in range(13)])
            short=prefix[:7]
            checks,risk,cover,cover_left=self.actual_blue_checks()
            remaining=[64,128,512]
            records,evidence,deferred,trace,paths=[],[],[],[],[]
            found,path,score,routine,ticket=self.route.choose_route(
                unit,prefix,[short],remaining,records,local_gain=5,cohesion_gain=8,
                tempo=tempo,evidence=evidence,deferred=deferred,prep_trace=trace,
                path_checks=paths,prioritize=priority,single=single,
                trace_enabled=enabled,blue_checks=checks)
            self.assertEqual((True,-1200,25,0),(found,path[-1],score,ticket))
            self.assertEqual((-1,0,"detector_pair_budget"),records[0][1:4])
            self.assertEqual((0,48),records[1][1:3])
            self.assertEqual([short[-1]],paths)
            self.assertGreater(risk.call_count,0)
            self.assertGreater(cover.call_count,0)
            proposal=NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                evidence=evidence[0],deferred=deferred[0],deferred_score=deferred[1],
                deferred_evidence=evidence[1],prep_trace=trace[0])
            endpoints=[]
            chosen,_=self.controller([opener,proposal],trace_enabled=enabled,endpoint_reads=endpoints)
            self.assertEqual((11,480,41,False),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
            self.assertFalse(chosen[-1])
            logs=self.chosen_record(chosen,remaining)
            self.assertEqual(1,len(logs))
            self.assertIn("|event=chosen|",logs[0])
            if enabled:
                self.assertEqual((3,unit.ObjectID,25),(trace[0].Rank,trace[0].UnitID,trace[0].Score))
                self.assertIn("aoe_alt_state=checked_clear aoe_alt_stage=deferred_prefix_outscored",logs[0])
                self.assertIn("aoe_alt_score=25",logs[0])
                self.assertIn("aoe_preparation=no_clear_blue_alternative",logs[0])
            else:
                self.assertNotIn("aoe_alt_state=",logs[0])
            self.assertEqual(["standard","standard"],unit.ActionPoints)
            observations.append((list(path),score,list(chosen[1]),chosen[2],list(unit.ActionPoints),
                remaining[:],records,paths,endpoints,risk.call_count,cover.call_count,
                cover_left[:],len(logs)))
        self.assertEqual(*observations)

    def test_controller_rejected_clear_reports_existing_gate_only(self):
        """Returned qualified Clear rejected at retention or final existing endpoint gate."""
        proposals,remaining,records=self.proposals()
        for kwargs,stage in ((dict(visited=[(12,-576)]),"controller_endpoint_rejected"),
                             (dict(reject_final=True),"controller_final_rejected")):
            observed=[]
            for enabled in (False,True):
                reads=[]
                chosen,_=self.controller(proposals,trace_enabled=enabled,endpoint_reads=reads,**kwargs)
                self.assertEqual((11,480,41),(chosen[0].ObjectID,chosen[1][-1],chosen[2]))
                if enabled:
                    self.assertIn("aoe_alt_state=checked_clear aoe_alt_stage="+stage,chosen[4])
                    self.assertIn("aoe_alt_score=33",chosen[4])
                observed.append((reads,chosen[2],list(chosen[1])))
            self.assertEqual(*observed)
        for kwargs in (dict(ready=True),dict(patrol=True),dict(threats=True),dict(already=True)):
            chosen,_=self.controller(proposals,**kwargs)
            self.assertNotIn("aoe_alt_state=",chosen[4])
        self.assertEqual(3,len(records))

    def test_dispatch_and_reset_contract(self):
        """Evidence follows the actual chosen route; limit only after native acceptance."""
        source=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        make=decision_flow(source)
        self.assertLess(make.index("BestMissionContactEvidence = PreContactEvidence;"),
                        make.index("BuildDispatchedMissionContact(BestUnit, BestPath"))
        self.assertLess(make.index("if (!bSuccess)"),make.index("if (bMove && bPreContactChoice)"))
        self.assertEqual(1,make.count("ComparePreparation("))
        self.assertEqual(1,make.count("TryFinishBudgetPreparation("))
        self.assertEqual(1,make.count("class'APX_MissionPlanner'.static.ChooseMove("))
        self.assertIn("DispatchedContactEvidence);",make)
        self.assertIn("bPreContactPoisonPrepared = false;", make)
        self.assertIn("bPreContactPoisonPrepared = false;", function_body(source, "ResolveMeleeFocus"))
        self.assertIn("bPreContactPoisonPrepared = false;",function_body(source,"StopAutoplay"))
        helper=SOURCE.read_text(encoding="utf-8-sig")
        self.assertEqual(1,make.count("FindShortPreparation("))
        self.assertEqual(1,helper.count("GetCurrentStat("))
        self.assertIn("Enemy.GetCurrentStat(eStat_Mobility)",function_body(helper,"ReadPoisonApproachMeters"))
        for forbidden in ("BuildPathToTile(","AssessRoute(",
                          "GetAmmo", "GetCooldown", "IsEngaged", "HasAbsoluteKnowledge"):
            self.assertNotIn(forbidden,helper)


if __name__=="__main__":
    unittest.main()


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires WOTC SDK")
class InstalledPoisonGeometryTests(unittest.TestCase):
    """Verify native geometry and the scope not covered by the nominal witness."""

    def test_stock_poison_geometry_and_floor_snap_contract(self):
        """Stock cylinder uses weapon radius; native floor and LOS still matter."""
        classes = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        factory = function_body((classes / "X2Ability_Viper.uc").read_text(encoding="utf-8-sig"),
                                "CreatePoisonSpitAbility")
        for fragment in ("CursorTarget.bRestrictToWeaponRange = true;",
                         "CylinderMultiTarget.bUseWeaponRadius = true;",
                         "CylinderMultiTarget.bUseOnlyGroundTiles = true;",
                         "CylinderMultiTarget.fTargetHeight = default.POISON_SPIT_CYLINDER_HEIGHT_METERS;",
                         "Template.TargetingMethod = class'X2TargetingMethod_ViperSpit';"):
            self.assertIn(fragment,factory)
        spit = (classes / "X2TargetingMethod_ViperSpit.uc").read_text(encoding="utf-8-sig")
        self.assertIn("extends X2TargetingMethod_Grenade",spit)
        self.assertEqual("return false;",function_body(spit,"UseGrenadePath").strip())
        grenade = (classes / "X2TargetingMethod_Grenade.uc").read_text(encoding="utf-8-sig")
        self.assertRegex(grenade,r"(?i)SnapToTile\s*=\s*true")
        self.assertIn("GetFloorPositionForTile(",function_body(grenade,"GetSplashRadiusCenter"))
        effect = (classes / "X2Effect_ApplyPoisonToWorld.uc").read_text(encoding="utf-8-sig")
        self.assertIn("FilterForLOS(",function_body(effect,"AddEffectToTiles"))
