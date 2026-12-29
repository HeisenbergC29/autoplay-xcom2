"""Check the ordinary opening choice on controlled observations, including the primary weapon reader."""
from itertools import product
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest

import test_contact_choice_v110 as choice
import test_precontact_poison as preparation
from opening_readiness_fixture import bind_ordinary
from test_live_unit_stats import UCArray, UnitFixture
from test_routine_contact_budget_v55 import PREPARATION, MISSION, compile_fragment
from test_ui_gating import function_body
from test_wounded_contact_search import tile


def bind_weapons(f, include_loss=False, reserve=False):
    """Use the production eligibility, shot, point-cost and range checks on a native-cache fixture."""
    f.env["Intel"].EnableFullIntel = True
    f.env["eInvSlot_SecondaryWeapon"] = "secondary"
    f.bind("FullOpeningCost", "Soldier,Shot", (
        ("foreach Shot.GetMyTemplate().AbilityCosts(Cost)", "for Cost in Shot.GetMyTemplate().AbilityCosts"),))
    f.bind("OpeningShotReady","Soldier,Primary,Shot",(
        ("foreach Shot.GetMyTemplate().AbilityCosts(Cost)","for Cost in Shot.GetMyTemplate().AbilityCosts"),))
    f.bind("OpeningPistol", "Soldier,Shot,Points")
    body = function_body(PREPARATION.read_text(),"OpeningShotLanes")
    body = body.replace("class'APX_FullIntel'.default.","Intel.")
    body = body.replace("for (Index = 0; Index < Threats.Length; ++Index)","for Index in range(Threats.Length)")
    body = re.sub(r"if \(HasPreparationWeaponLane\((.*?)\)\)",
                  r"Found,RemainingLOS = HasPreparationWeaponLane(\1); if (Found)",body)
    outputs = ",LostCost,ReserveCost" if reserve else ",LostCost" if include_loss else ""
    body = re.sub(r"return ([^;]+);",r"return (\1,RemainingLOS" + outputs + ");",body)
    body = "Cache = MakeStruct(); Scan = MakeScan(); Lanes = 0;" + body
    return preparation.compile_actual("OpeningShotLanes","Soldier,Position,Threats,bStationary,RemainingLOS",
                                      body,dict(f.env,**f.helpers))


class OpeningWeapons(unittest.TestCase):
    """Separate an affordable shot from a future target or a reserve action."""

    def setUp(self):
        """Install an arbitrarily named primary action that requires two AP."""
        self.fx = f = preparation.PreContactPoisonTests()
        f.setUp()
        self.unit = unit = f.preparer
        self.weapon, _, self.shot, self.action = f.install_primary(unit, cost=2)
        self.item = unit.GetItemInSlot("primary")
        self.item.Ammo = 2
        self.action.GetSourceWeapon = lambda:self.item
        self.row = f.weapon_caches[unit.ObjectID][0]
        self.row.AvailableCode = "AA_NoTargets"
        self.threats = UCArray([NS(ObjectID=f.enemy.ObjectID),NS(ObjectID=f.reader.other.ObjectID)])
        self.read = bind_weapons(f)

    def lanes(self, stay=True, remaining=12):
        """Run the actual reader before or after paying for a blue move."""
        position = self.unit.TileLocation if stay else self.fx.preparation[-1]
        return self.read(self.unit,position,self.threats,stay,remaining)

    def test_stationary_only_and_direct_fire(self):
        """Moving loses a full-AP primary. A cheap reaction alone does not count as a direct shot."""
        before = list(self.unit.ActionPoints)
        self.assertEqual((1,10), self.lanes())
        self.assertEqual((0,11), self.lanes(False))  # One ray establishes the lost primary lane.
        self.assertEqual(before, self.unit.ActionPoints)
        self.weapon.iTypicalActionCost = 1
        self.assertEqual((1,10), self.lanes(False))
        self.row.AvailableCode = "AA_Success"
        self.shot.AbilityToHitCalc.bReactionFire = True
        self.assertEqual((0,12), self.lanes())

    def test_typed_points_and_ammo(self):
        """Use the UC typed-AP reader. No empty or underfunded shot is a response."""
        cost = self.shot.AbilityCosts[0]
        cost.AllowedTypes = UCArray(["standard"])
        cost.GetPointCost = lambda *_:2
        self.fx.env["Mission"].CanAttackWithActionPoints = compile_fragment(
            "typed","Ability,UnitState,Points",
            function_body(MISSION.read_text(),"CanAttackWithActionPoints")
            .replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)", "for Cost in Ability.GetMyTemplate().AbilityCosts")
            .replace("for (TypeIndex = 0; TypeIndex < APCost.AllowedTypes.Length; ++TypeIndex)",
                     "for TypeIndex in range(APCost.AllowedTypes.Length)")
            .replace("for (PointIndex = 0; PointIndex < Points.Length; ++PointIndex)",
                     "for PointIndex in range(Points.Length)"),self.fx.env)
        self.unit.ActionPoints[:] = ["move","standard"]
        self.assertEqual((0,12), self.lanes())
        self.unit.ActionPoints[:] = ["standard","standard"]
        self.assertEqual(1, self.lanes()[0])
        self.item.Ammo = 0
        self.assertEqual((0,12), self.lanes())
        self.item.Ammo = 1
        self.shot.AbilityCosts.AddItem(NS(Class="X2AbilityCost_Ammo",
            CanAfford=lambda *_:"AA_Success" if self.item.Ammo >= 2 else "AA_CannotAfford_AmmoCost"))
        self.assertEqual((0,12), self.lanes())
        self.item.Ammo = 2
        self.assertEqual(1, self.lanes()[0])

    def test_limits_range_duplicates_and_stale(self):
        """Keep separate target bits, consume real rays and discard a replaced frame."""
        f = self.fx
        f.weapon_caches[self.unit.ObjectID].append(self.row)
        self.assertEqual((-1,0), self.lanes(remaining=1))
        self.assertEqual((1,0), self.lanes(remaining=2))
        self.weapon.iRange = 1
        self.shot.AbilityTargetStyle.GetHitRange = lambda _:10
        self.assertEqual((0,10), self.lanes())
        self.shot.AbilityTargetStyle.GetHitRange = lambda _:128
        f.blocked_weapon_positions.add(self.unit.TileLocation)
        self.assertEqual(0,self.lanes()[0])
        f.blocked_weapon_positions.clear()
        f.history.GetGameStateFromHistory.side_effect = [object(),object()]
        self.assertEqual((-1,12),self.lanes())

    def test_missing_weapon_wrong_owner_disabled_and_no_input(self):
        """Reject unavailable responses without asking the engine for a target."""
        self.row.AvailableCode = "AA_CannotAfford_AmmoCost"
        self.assertEqual((0,12),self.lanes())
        self.row.AvailableCode = "AA_Success"
        self.action.OwnerStateObject.ObjectID = 33
        self.assertEqual((0,12),self.lanes())
        self.unit.GetItemInSlot = lambda _:None
        self.assertEqual((-1,12),self.lanes())
        self.fx.env["Intel"].EnableFullIntel = False
        self.assertEqual((-1,12), self.lanes())


class OpeningChoice(unittest.TestCase):
    """Exercise the real opening branch, route geometry, scoring and controller replacement."""

    def setUp(self):
        """Two candidate paths, a shared first contact, and full health unless specified."""
        self.case = choice.ContactChoice()
        self.case.setUp()
        self.s = s = self.case.s
        s.soldier.GetCurrentStat = lambda _:5
        s.fx.context.combat = False
        bind_ordinary(s)
        self.propose = self.case.ordinary
        self.rays = set()
        s.contact.target.TileLocation = tile(6)
        s.contact.world.CanSeeTileToTile.side_effect = lambda a,b:(
            (a,b) in self.rays, NS(DefaultTargetDist=200**2))

    def additional(self, position):
        """Allow one specific hostile to see one step of the route."""
        self.rays.add((self.s.contact.target.TileLocation,position))

    def winner(self, proposals, expected):
        """Controller winner must be stable under both scan orders."""
        for order in (proposals, proposals[::-1]):
            self.assertEqual(expected,self.s.fx.controller_selection(order)[0].ObjectID)

    def test_repeated_passage_and_alternative(self):
        """A contact only in transit may reverse the winner, without preventing useful progress."""
        s = self.s
        s.contact.known.AddItem(s.contact.known[0])
        before = self.propose(1,gain=12)
        other = self.propose(2,gain=10)
        self.winner([before,other],1)
        self.additional(tile(2))
        self.additional(tile(3))
        p = self.propose(1,gain=12)
        self.assertIn("route_threats=2 shooters=0 matched_shots=0",p.evidence)
        self.assertIn("readiness_cost=12",p.evidence)
        self.winner([p,other],2)
        self.winner([self.propose(1,gain=30),other],1)
        self.assertGreater(self.propose(1,gain=-16).score,2)
        self.assertTrue(p.found)

    def test_full_ap_shot_from_cache_through_squad_choice(self):
        """Join real equipment checks to the candidate gate for both actors and actual route contacts."""
        s = self.s
        f = preparation.PreContactPoisonTests()
        f.setUp()
        primary = {}
        for actor, cost in ((f.opener,1),(f.preparer,2)):
            _,_,_,shot = f.install_primary(actor,cost)
            item = actor.GetItemInSlot("primary")
            item.Ammo = 2
            shot.GetSourceWeapon = lambda w=item:w
            primary[actor.ObjectID] = item
            f.weapon_caches[actor.ObjectID][0].AvailableCode = "AA_NoTargets"
        read = bind_weapons(f)
        f.reader.other.TileLocation = preparation.Tile(720)
        def sight(start,target,out):
            """The stationary marksman covers the second hostile, the other rifle covers the first."""
            out.DefaultTargetDist = 400
            out.bVisibleFromDefault = True
            return ((start in (f.opener.TileLocation,f.opening[-1]) and target==f.enemy.TileLocation)
                    or (start==f.preparer.TileLocation and target==f.reader.other.TileLocation))
        f.weapon_sight.side_effect = sight
        actors = {1:f.opener,2:f.preparer}
        enemies = {25:f.enemy,10:f.reader.other}
        def mapped(unit,position,threats,stationary,left):
            """Translate the two native fixture coordinate systems and IDs, leaving evaluation in UC."""
            actor = actors[unit.ObjectID]
            endpoint = f.opening[-1] if unit.ObjectID==1 else f.preparation[-1]
            point = actor.TileLocation if stationary else endpoint
            refs = UCArray(NS(ObjectID=enemies[r.ObjectID].ObjectID) for r in threats)
            return read(actor,point,refs,stationary,left)
        s.env["Poison"].OpeningShotLanes.side_effect = mapped
        self.additional(tile(5))
        self.additional(tile(5,3))
        first = self.propose(1,gain=12)
        second = self.propose(2,gain=15)
        self.assertIn("shooters=2 matched_shots=2",first.evidence)
        self.assertIn("shooters=1 matched_shots=1",second.evidence)
        self.winner([first,second],1)
        primary[f.preparer.ObjectID].Ammo = 0
        self.winner([self.propose(1,gain=12),self.propose(2,gain=15)],2)

    def test_bounded_snapshot_and_unknown_first_contact_keep_movement(self):
        """One stale unit is not a new threat. A capped scan retains positive witnesses."""
        s = self.s
        collect = s.contact.uc.CollectOpeningThreats
        path = UCArray(s.paths[1])
        known = UCArray(s.contact.known)
        self.additional(path[-1])
        for uid in range(70,74):
            enemy = UnitFixture(uid,"ModContact",9,"Alien")
            enemy.UnitSize = 1
            enemy.TileLocation = tile(6,uid-69)
            enemy.GetVisibilityRadius = lambda:5
            s.contact.objects[uid] = enemy
            known.AddItem(NS(ObjectID=uid))
            self.rays.add((enemy.TileLocation,path[-1]))
        threats = UCArray()
        complete,pairs,tiles,left = collect(s.soldier,path,known,2,96,12,32,threats)
        self.assertEqual((False,93,11,29),(complete,pairs,tiles,left))
        self.assertEqual([25,10,70,71],[r.ObjectID for r in threats])
        s.contact.target.IsAlive.return_value = False
        self.assertIn("route_threats=1",self.propose(1).evidence)
        s.contact.detector.bRemoved = True
        p = self.propose(1)
        self.assertTrue(p.found)
        self.assertIn("readiness_partial=True",p.evidence)
        self.assertIn("route_threats=0",p.evidence)
        self.assertGreater(p.score,2)

    def test_one_partner_two_targets_and_complementary_lanes(self):
        """One multi-target shooter cannot stand in for two. Use the best distinct allocation."""
        s = self.s
        self.additional(tile(5))
        s.lanes[2,True,10] = s.lanes[2,True,25] = 1
        one = self.propose(1)
        self.assertIn("route_threats=2 shooters=1 matched_shots=1",one.evidence)
        s.lanes[1,False,25] = 1
        two = self.propose(1)
        self.assertIn("shooters=2 matched_shots=2",two.evidence)
        self.assertGreater(two.score,one.score)
        s.lanes[2,True,10] = 0
        self.assertIn("shooters=2 matched_shots=1",self.propose(1).evidence)
        s.unsafe.add(2)
        self.assertIn("shooters=1",self.propose(1).evidence)
        s.unsafe.clear()
        s.ready.add(s.partner.TileLocation)
        self.assertIn("shooters=1",self.propose(1).evidence)
        s.ready.clear()
        s.roster.append(s.partner)
        self.assertIn("shooters=2 matched_shots=1",self.propose(1).evidence)

    def test_exposed_fragile_partner_even_after_spending_ap(self):
        """Fragility matters only if a sampled enemy sees the partner."""
        s = self.s
        self.additional(tile(4))
        healthy = self.propose(1)
        s.partner.GetCurrentStat = lambda _:1
        s.fx.set_points(2)
        safe = self.propose(1)
        self.assertEqual(healthy.score,safe.score)
        self.assertIn("fragile_exposed=False",safe.evidence)
        self.rays.add((s.contact.detector.TileLocation,s.partner.TileLocation))
        exposed = self.propose(1)
        self.assertLess(exposed.score,safe.score)
        self.assertIn("fragile_exposed=True",exposed.evidence)
        self.assertIn("shooters=0",exposed.evidence)

    def test_score_in_both_orders_with_a_depleted_pool(self):
        """Pass the first review's actual remainder to the second before comparing proposals."""
        self.additional(tile(3))
        self.additional(tile(3,3))
        self.s.lanes[1,False,25] = 1
        for checks,los in ((2,16),(16,6),(96,64)):
            by_order = []
            for first,second in ((1,2),(2,1)):
                a = self.propose(first,gain=10+2*first,checks=checks,tiles=4,los=los,later=1)
                self.assertGreaterEqual(a.checks,checks//2)
                self.assertGreaterEqual(a.los,los//2)
                b = self.propose(second,gain=10+2*second,checks=a.checks,tiles=4+a.tiles,los=a.los)
                self.assertGreaterEqual(min(b.checks,b.los,b.tiles),0)
                for proposal in (a,b):
                    self.assertIn("readiness_partial=" + str(checks<96),proposal.evidence)
                by_order.append(({first:a.score,second:b.score}, self.s.fx.controller_selection([a,b])[0].ObjectID))
            self.assertEqual(by_order[0],by_order[1])

    def test_unused_shares_and_last_indivisible_checks(self):
        """Keep unspent shares available, also when a share rounds down to zero."""
        self.additional(tile(5))
        p = self.propose(1,checks=96,tiles=4,los=64,later=3)
        self.assertEqual((95,3,59),(p.checks,p.tiles,p.los))
        self.assertIn("readiness_partial=False",p.evidence)
        p = self.propose(1,checks=1,tiles=4,los=1,later=1)
        self.assertEqual((1,1),(p.checks,p.los))
        self.assertIn("readiness_partial=True",p.evidence)
        self.assertIn("route_threats=1",p.evidence)

    def test_shared_limits_unavailable_and_stale(self):
        """When the sample is short keep the original contact and never certify clearance."""
        s = self.s
        self.additional(tile(4))
        for kw in (dict(tiles=0),dict(checks=0),dict(los=0),dict(los=2)):
            p = self.propose(1,**kw)
            self.assertIn("readiness_partial=True",p.evidence)
            self.assertIn("route_threats=1",p.evidence)
            self.assertGreaterEqual(min(p.checks,p.tiles,p.los),0)
        s.lanes[2,True,25] = -1
        self.assertIn("support_id=-1",self.propose(1).evidence)
        before = s.env["Poison"].OpeningShotLanes.call_count
        s.contact.full_intel.EnableFullIntel = False
        self.assertEqual(80,self.propose(1).score)
        self.assertEqual(before,s.env["Poison"].OpeningShotLanes.call_count)
        s.contact.full_intel.EnableFullIntel = True
        def replace(unit,position,threats,stationary,left):
            """Replace the exact frame during observation without advancing the index."""
            s.frame = object()
            return 0,left
        s.env["Poison"].OpeningShotLanes.side_effect = replace
        self.assertFalse(self.propose(1).found)

    def test_blue_cost_and_endpoint_hazards(self):
        """Withhold only the forecast if the blue cost or destination is not safe."""
        s = self.s
        points = s.env["OpeningMovePoints"]
        path = UCArray(s.paths[1])
        self.assertEqual(1,points(s.soldier,path,[]))
        self.assertEqual(-1,points(s.soldier,path,[path[-1]]))
        points.__globals__["DetonationHazards"] = NS(ReadDelayedRisk=lambda _:(5,5,0,1))
        self.assertEqual(-1,points(s.soldier,path,[]))
        points.__globals__["DetonationHazards"] = None
        s.cache[1].GetPathCostToTile = lambda t:7 if t==path[1] else 4
        self.assertEqual(-1,points(s.soldier,path,[]))

    def test_distinct_assignments_against_brute_force(self):
        """Compare every three-shooter, three-target graph with direct enumeration."""
        assign = self.s.env["MatchedOpeningShots"]
        for rows in product(range(8),repeat=3):
            optimum = max(len({x for x in targets if x>=0}) for targets in product(*[
                [-1]+[i for i in range(3) if row & (1<<i)] for row in rows]))
            self.assertEqual(optimum,assign(UCArray(rows),3),rows)
        self.assertEqual(4,assign(UCArray([15,1,2,4,0,0,0]),4))
        self.assertEqual(0,assign(UCArray([1]*8),4))
        self.assertEqual(0,assign(UCArray([1]),5))
        cost = self.s.env["OpeningDeficitCost"]
        self.assertEqual(18,cost(2.5,4,0,True))
        self.assertEqual(7,cost(7,2,1,False))
        self.assertEqual(0,cost(0,2,2,False))

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_sdk_stock_affordability(self):
        """Check the stock read-only ammunition and charge paths selected by the UC guard."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"])/"XComGame"/"Classes"
        ammo = function_body((sdk/"X2AbilityCost_Ammo.uc").read_text(encoding="cp1252"),"CanAfford")
        charges = function_body((sdk/"X2AbilityCost_Charges.uc").read_text(encoding="cp1252"),"CanAfford")
        sniper = function_body((sdk/"X2Ability_WeaponCommon.uc").read_text(encoding="cp1252"),
                                "Add_SniperStandardFire")
        self.assertIn("ActionPointCost.bAddWeaponTypicalCost = true",sniper)
        self.assertIn("AmmoCost.iAmmo = 1",sniper)
        self.assertIn("TargetVisibilityCondition.bAllowSquadsight = true",sniper)
        self.assertIn("Weapon.Ammo >= iAmmo",ammo)
        self.assertIn("kAbility.GetCharges() >= NumCharges",charges)
        self.assertNotIn("ApplyCost(",ammo+charges)
