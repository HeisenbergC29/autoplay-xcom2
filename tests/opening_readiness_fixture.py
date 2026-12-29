"""Execute #434 route, shooting, allocation and decision methods with native inputs replaced."""
import re
from types import SimpleNamespace as NS
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, CONTACT, MISSION, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


def new_readiness():
    """Initialize the local UnrealScript struct without reusing any previous decision."""
    return NS(Threats=UCArray(), Rows=UCArray(), Response=0, SupportID=0, AfterMoveAP=0,
              bPartial=False, bFragileExposed=False, LostCost=0, ReserveCost=0)


def bind_ordinary(s):
    """Adapt only language syntax, counters and the game boundary around the normal controller gate."""
    if hasattr(s, "opening"):
        return
    s.opening = True
    s.frame = object()
    s.contact.history.GetGameStateFromHistory = lambda i:s.frame if i==s.contact.index else None
    s.contact.target.GetVisibilityRadius = lambda:5
    s.contact.target.UnitSize = 1
    s.contact.world.CanSeeTileToTile.side_effect = lambda a,b:(False,NS(DefaultTargetDist=0))
    s.env.update(Max=max, XComGameState_Unit=lambda u:u, NewReview=new_readiness, DetonationHazards=None,
                 Hazard=NS(HasBlockingHazard=lambda *_:False))
    s.env["Combat"].IsFragileSearcher = load_uc_function(CLASSES/"APX_CombatPlanner.uc","IsFragileSearcher")
    s.mission.ReadDetonationPathAP = compile_fragment("path_ap","Cache,Path,Mobility,MaxAP,CacheLimit=0",
        function_body(MISSION.read_text(),"ReadDetonationPathAP"),s.env)
    for uid,cache in s.cache.items():
        cache.GetCacheOriginAndMaxCost = lambda i=uid:(s.paths[i][0],6)

    def lanes(unit, position, threats, stationary, remaining):
        """Stand in for the separately executed equipment reader at the ranking boundary."""
        values = [s.lanes.get((unit.ObjectID,stationary,r.ObjectID),0) for r in threats]
        if remaining < len(values) or min(values)<0:
            return -1,max(0,remaining-len(values))
        return sum(v << i for i,v in enumerate(values)),remaining-len(values)
    s.env["Poison"].OpeningShotLanes = Mock(side_effect=lanes)
    def mover(*args):
        """Only the mover requests the optional cost lost to a blue action."""
        result = s.env["Poison"].OpeningShotLanes(*args)
        return (*result, *([0] * (4-len(result))))
    s.env["ReadMover"] = mover
    s.env.update(SupportsAnchorVisibility=s.contact.uc.SupportsAnchorVisibility,
                 HasMeleeContactGeometry=s.contact.uc.HasMeleeContactGeometry)
    collect = function_body(CONTACT.read_text(),"CollectOpeningThreats")
    collect = collect.replace("class'APX_FullIntel'.default.","FullIntel.")
    collect = collect.replace("else if (HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS))",
        "else { Seen,RemainingLOS = HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS); if (Seen)")
    collect = collect.replace("Threats.AddItem(Ref);","Threats.AddItem(Ref); }")
    collect = re.sub(r"return ([^;]+);",r"return (\1,RemainingChecks,RemainingTiles,RemainingLOS);",collect)
    s.contact.uc.CollectOpeningThreats = compile_fragment("CollectOpeningThreats",
        "Soldier,Path,Contacts,Slot,RemainingChecks,RemainingTiles,RemainingLOS,Threats", "bPartial=false;"+collect,s.env)
    s.bind("MatchedOpeningShots","Rows,ThreatCount",(
        ("for (Mask = Reachable.Length - 1; Mask >= 0; --Mask)","for Mask in range(Reachable.Length-1,-1,-1)"),
        ("for (Bit = 1; Bit < Reachable.Length; Bit = Bit * 2)","for Bit in (1 << i for i in range(ThreatCount))")),
        prefix="Best=0;")
    s.bind("OpeningDeficitCost","Existing,ThreatCount,Matched,bFragileExposed",prefix="Deficit=0;")
    s.bind("FullCostGap", "LostCost,AfterMoveAP,Response,SupportID,bPartial")
    s.bind("OpeningMovePoints","Soldier,Path,ReadyBounds",(
        ("Visualizer.m_kReachableTilesCache.GetCacheOriginAndMaxCost(Origin, Limit);",
         "Origin,Limit = Visualizer.m_kReachableTilesCache.GetCacheOriginAndMaxCost();"),
        ("if (class'APX_HazardKnowledge'.static.HasBlockingHazard", """if (DetonationHazards != none)
         { Risk, Damage, Centers, Coverage = DetonationHazards.ReadDelayedRisk(Destination); }
         if (class'APX_HazardKnowledge'.static.HasBlockingHazard"""),
        ("DetonationHazards.ReadDelayedRisk(Destination, Damage, Centers, Coverage)", "Risk")))
    out="return (RemainingChecks,RemainingLOS);"
    exposure = function_body(s.source,"CheckOpeningExposure")
    exposure = exposure.replace("class'APX_CombatPlanner'.static.","Combat.")
    exposure = re.sub(r"else if \(class'APX_ContactEnvelope'\.static\.HasMeleeContactGeometry\((.*?)\)\)",
                      r"else { Seen,RemainingLOS = Contact.HasMeleeContactGeometry(\1); if (Seen)",
                      exposure,flags=re.S)
    exposure = exposure.rstrip()+"}"
    s.env["CheckOpeningExposure"] = compile_fragment("CheckOpeningExposure",
        "Partner,Review,RemainingChecks,RemainingLOS",exposure.replace("return;",out)+out,s.env)
    s.bind("ReadOpeningResponses","Soldier,Path,ReadyBounds,Review,RemainingChecks,RemainingLOS",(
        ("Lanes = class'APX_PreContactPoison'.static.OpeningShotLanes(\n            Soldier,",
         "Lanes,RemainingLOS,Review.LostCost,Review.ReserveCost = ReadMover(Soldier,"),
        ("false, RemainingLOS, Review.LostCost, Review.ReserveCost);", "false, RemainingLOS);"),
        ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Partner)","foreach Roster(Partner)"),
        ("class'APX_SquadPlanner'.static.","Squad."),
        ("Lanes = class'APX_PreContactPoison'","Lanes,RemainingLOS = class'APX_PreContactPoison'"),
        ("CheckOpeningExposure(Partner,","RemainingChecks,RemainingLOS = CheckOpeningExposure(Partner,"),
        ("Review.SupportID = -1;","Review.SupportID = -1; "+out)),prefix="Scanned=Lanes=0;")
    s.env["TerrainCost"] = getattr(s, "terrain_cost", lambda *args: 0.0)
    s.bind("ReviewOpening","Soldier,Path,Contacts,Slot,ReadyBounds,RemainingChecks,RemainingTiles,RemainingLOS,Detail,Gap",(
        ("local OpeningReadiness Review;","Review = NewReview();"),
        ("class'APX_ConeTerrain'.static.ApproachTerrainCost(", "TerrainCost("),
        ("RemainingLOS / 2","RemainingLOS // 2"),
        ("Review.bPartial = !class'APX_ContactEnvelope'.static.CollectOpeningThreats(",
         "Complete,Checks,RemainingTiles,Budget = Contact.CollectOpeningThreats("),
        ("RemainingChecks -= Min(96, RemainingChecks)","Review.bPartial = !Complete; RemainingChecks -= Min(96, RemainingChecks)"),
        ("ReadOpeningResponses(Soldier,","RemainingChecks,Budget = ReadOpeningResponses(Soldier,")),
        "RemainingChecks,RemainingTiles,RemainingLOS,Detail,Gap")
