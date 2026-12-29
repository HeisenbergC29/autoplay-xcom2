"""#516. Execute the terrain and reply readers with native actors and grid queries doubled."""
from copy import copy
from itertools import product
import os
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_blast_bounds_v92 as blasts
import test_cone_replies as cones
import test_ready_explosion_melee as native
from test_live_unit_stats import UCArray
from test_ready_explosion_move import new_snapshot
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, CHECKS, function_body

SOURCE = CHECKS.without_comments((CLASSES / "APX_ConeTerrain.uc").read_text())
FIELDS = ("Scan Observer Destination Offers bReady bFragileFloor FloorKind FloorID LowerZ Missing "
          "MaxOnHit MaxOnMiss PossibleBlastID bReadyBlast bExposedFloor bExposedCover").split()
tile, ref = cones.tile, cones.ref


def compile_terrain():
    """Adapt only UC syntax, value-copy tiles, zero defaults and scalar output slots."""
    methods = {}
    for name, args in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\(([^)]*)\)", SOURCE, re.S):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg.strip())
        body = function_body(SOURCE, name)
        body = body.replace("class'APX_FullIntel'.static.", "Intel.")
        body = body.replace("class'XComWorldData'.const.WORLD_StepSize", "96")
        body = body.replace("local WorldOffer Offer;", "Offer=NS(OnHit=0,OnMiss=0,Flags=0);")
        body = body.replace("local float Angle;", "Angle=0;")
        body = body.replace("Probe = Origin;", "Probe=copy(Origin);")
        body = body.replace("Probe = Tile;", "Checked=0; Probe=copy(Tile);")
        for axis in ("X", "Y"):
            body = body.replace(f"for ({axis} = -1; {axis} <= 1; ++{axis})", f"for {axis} in range(-1,2)")
        body = body.replace("for (Index = 0; Index < Min(12, Enemies.Length); ++Index)",
                            "Cost=0; for Index in range(Min(12, Enemies.Length))")
        body = body.replace("IsFloorTile(Probe)", "IsFloorTile(copy(Probe))")
        body = body.replace("Destination = Tile;", "Destination=copy(Tile);")
        body = body.replace("for (Depth = 0; Depth < 8; ++Depth)", "for Depth in range(8)")
        body = body.replace("for (Index = 0; Index < Scan.Standing + Scan.Approaching; ++Index)",
                            "for Index in range(Scan.Standing + Scan.Approaching)")
        body = body.replace("Ability = Scan.StrikeAt(Index, Enemy, Weapon, Position);",
                            "Ability,Enemy,Weapon,Position=Scan.StrikeAt(Index,none,none,-1);")
        if name == "LandingWitness":
            body = body.replace("class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy, Strike)",
                                "ReachOf(Enemy)").replace("Reach = ReachOf", "Reach, Strike, _, _ = ReachOf")
            body = body.replace("class'APX_ConeReplies'.static.", "Replies.")
            body = body.replace("class'APX_MeleeReplies'.static.ConeDamage(Strike.GetMyTemplate(), none, Low, High, Pierce)",
                                "Replies.APX_MeleeReplies.ConeDamage(Strike.GetMyTemplate(), none, 0, 0, 0)[0]")
        if name == "Evaluate":
            body = re.sub(r"return ([^;]+);", r"return (\1,RemainingCoverChecks);", body)
        if name == "ExposureFor":
            body = re.sub(r"return ([^;]+);", r"return (\1,CoverLevel,Radius,Flags);", body)
        methods[name] = compile_fragment(name, params, "global " + ",".join(FIELDS) + ";" + body, {}).__code__
    return methods


def scenery(fixture, contacts):
    """Reuse #54's real bounds, object opportunities, route budgets and cached contacts."""
    api = blasts.bind_risks(fixture, contacts, NS(Read=Mock(return_value=(1, 6.0))))
    env = vars(api)
    env["FutureBlastStillPossible"] = fixture.uc.ReadyExplosionPlayerID.__globals__["FutureBlastStillPossible"]
    source = CHECKS.without_comments(fixture.source)
    for name in ("ReadExitBounds", "PossibleBlastSource"):
        body = function_body(source, name)
        body = re.sub(r"local int ([^;]+);", lambda m: "".join(f"{p.strip()}=0;" for p in m[1].split(",")), body)
        body = body.replace("for (Index = 0; Index < Snapshot.FutureIDs.Length; ++Index)",
                            "for Index in range(Snapshot.FutureIDs.Length)")
        params = "Observer,Snapshot,Bounds" if name == "ReadExitBounds" else "Observer,Tile,Snapshot"
        env[name] = compile_fragment(name, params, body, env)
    return api


class TerrainTests(unittest.TestCase):
    """Join #514's real attack and defense methods to the bounded scenery snapshot."""

    @classmethod
    def setUpClass(cls):
        """Share cone compilation without inheriting or rerunning the #514 test cases."""
        cones.ConeTests.setUpClass()
        cls.methods = compile_terrain()

    def setUp(self):
        """Use the same visible actors, history, owner and frame for both observations."""
        self.c = c = cones.ConeTests()
        c.setUp()
        self.tile = c.victim.TileLocation
        for enemy in (c.a, c.b):
            self.configure(enemy)
        self.fx = fx = native.ReadyExplosionTests()
        fx.setUp()
        fx.history.index = 7
        self.visits = fx.history.visits
        c.history.iter_rows = fx.history.iter_rows
        c.history.objects, c.history.rows = c.objects, fx.history.rows
        fx.history = c.history
        self.world = w = c.f.world
        self.floors = {1, 5}
        w.IsFloorTile = Mock(side_effect=lambda p:p.Z in self.floors)
        w.TileHasFloorThatIsDestructible = Mock(side_effect=lambda p:p.Z == 5)
        w.GetCoverTypeForTarget = Mock(side_effect=lambda origin, dest, angle:2 if origin.X > dest.X else 1)
        w.IsTileOutOfRange = lambda p:p.Z < 0
        self.state, self.support = fx.destructible(40)
        self.state.TileLocation = self.tile
        self.support.Toughness.bFragile = False
        w.GetFloorTileActor = Mock(return_value=self.support)
        fx.uc = native.bind_readers(fx.source, dict(XCOMHISTORY=c.history, TACTICALRULES=c.rules,
                                                   XWORLD=w, Visibility=fx.visibility))
        fx.uc.ReadyExplosionPlayerID.__globals__["eTeam_XCom"] = "XCom"
        c.f.f.known = c.f.visible
        self.cover = scenery(fx, c.f.f)
        self.snapshot = new_snapshot()

    def configure(self, enemy):
        """Set the stock cone's separate world defaults and the raw radius query."""
        action = enemy.strike
        enemy.cone.ConeLength = 288
        enemy.cone.bUseWeaponRangeForLength = False
        action.GetAbilityRadius = Mock(return_value=288)
        vars(action.hit).update(EnvironmentalDamageAmount=15, bApplyToWorldOnHit=True,
                                bApplyToWorldOnMiss=True, bApplyWorldEffectsForEachTargetLocation=False)
        vars(action.GetMyTemplate()).update(bFragileDamageOnly=False, bCheckCollision=False)

    def reader(self):
        """Provide stock actor casts, zeroed UC fields and a fresh reader for one destination."""
        item = NS()
        env = vars(item)
        env.update({k:0 for k in FIELDS})
        env.update({k:int(v) for k,v in re.findall(r"const (\w+) = (\d+);", SOURCE)})
        env.update(Scan=None, Min=min, FMin=min, XComGameState_Unit=lambda u:u, XCOMHISTORY=self.c.history, XWORLD=self.world, Intel=self.c.f.intel,
                   Cover=self.cover, UCArray=UCArray, Offers=UCArray(), NS=NS, Max=max, INDEX_NONE=-1, copy=copy,
                   CT_None=0, CT_MidLevel=1, CT_Standing=2,
                   XComDestructibleActor=lambda x:native.cast(x, native.ACTOR),
                   XComGameState_Destructible=lambda x:native.cast(x, native.DESTRUCTIBLE_STATE),
                   X2Effect_ApplyWeaponDamage=self.c.f.f.env["X2Effect_ApplyWeaponDamage"])
        for name, code in self.methods.items():
            env[name] = FunctionType(code, env)
        return item

    def assess(self, where=None, *, valid=True, budget=3):
        """Run both public entry points and verify a single shared inspection is charged."""
        where = where or self.tile
        result = self.reader()
        replies = self.c.scan(where)
        self.assertEqual((valid, budget-1), result.Evaluate(self.c.victim, where, replies, self.snapshot, budget))
        return result

    def test_landing_witness(self):
        """Carry the real unarmed source across floors without promising a path or a collapse."""
        reader = self.reader()
        reader.Replies = self.c.reader()
        reader.ReachOf = self.c.f.plan.GetMeleeThreatReach
        reader.Square = lambda x:x*x
        tile = copy(self.tile)
        tile.Z = 1
        self.assertEqual(2, reader.LandingWitness(self.c.a, tile))
        self.c.a.strike.hit.EnvironmentalDamageAmount = 0
        self.assertEqual(1, reader.LandingWitness(self.c.a, tile))
        tile.X += 100
        self.assertEqual(0, reader.LandingWitness(self.c.a, tile))

    def test_roof(self):
        """D13–17 roof. Preserve two sources, distinct cover directions and one effect per outcome."""
        self.c.f.visible.append(ref(63506))
        t = self.assess()
        self.assertEqual((1,40,1,True,True), (t.FloorKind,t.FloorID,t.LowerZ,t.bExposedFloor,t.bExposedCover))
        self.assertEqual((2,0,15,15,5,5), (t.Offers.Length,t.Missing,t.MaxOnHit,t.MaxOnMiss,t.Scan.LossLow,t.Scan.LossHigh))
        for miss in (True,False):
            self.assertEqual((15,2,288,0), t.ExposureFor(63506,miss,0,0,0))
            self.assertEqual((15,1,288,0), t.ExposureFor(63507,miss,0,0,0))
        self.assertEqual((-1,-1,-1,0), t.ExposureFor(555,False,0,0,0))
        self.assertEqual((None,None,None,-1), t.Scan.StrikeAt(-1,None,None,0))
        self.assertEqual((None,None,None,-1), t.Scan.StrikeAt(2,None,None,0))
        self.assertTrue(t.Scan.Matches(self.c.victim,self.tile))
        self.assertEqual(2, self.world.GetCoverTypeForTarget.call_count)
        self.assertEqual(5, self.world.IsFloorTile.call_count)
        for enemy in (self.c.a,self.c.b):
            enemy.strike.GetSourceWeapon.assert_called_once()
            enemy.strike.GetAbilityRadius.assert_called_once()
            enemy.cone.GetCollisionValidTilesForLocation.assert_called_once()
            enemy.cache.BuildPathToTile.assert_not_called()
        self.assertEqual(tile(26,13,5), self.c.victim.TileLocation)

    def test_positions(self):
        """D6, D13–18. Observe ground independently and withhold the future approach angle."""
        c = self.c
        c.f.visible.clear()
        for enemy in (c.foe(63501,24,28,1), c.foe(63502,26,24,1)):
            self.configure(enemy)
        for pos in (tile(27,16,5), self.tile):
            t = self.assess(pos)
            self.assertEqual((2,0,1,1), (t.Missing,t.Offers.Length,t.FloorKind,t.LowerZ))
        c.f.visible[:] = [ref(63506), ref(63507)]
        for pos in (tile(30,8,1),tile(20,14,1),tile(16,26,1)):
            t = self.assess(pos)
            self.assertEqual((2,0,-1), (t.Missing,t.FloorKind,t.LowerZ))
        t = self.assess(tile(31,14,5))
        self.assertEqual((2,True,False), (t.Scan.Approaching,t.bExposedFloor,t.bExposedCover))
        for enemy in (c.a,c.b):
            self.assertEqual((15,-1,288,0), t.ExposureFor(enemy.ObjectID,True,0,0,0))
            enemy.cache.BuildPathToTile.assert_called_once()
        c.stats["hp"] = 7
        c.victim = c.objects[63474]
        c.victim.TileLocation = tile(30,8,1)
        c.b.TileLocation.X, c.b.TileLocation.Z = 27, 1
        t = self.assess(c.victim.TileLocation)
        self.assertEqual((1,1,0,False,15), (t.Scan.Approaching,t.Missing,t.FloorKind,t.bExposedFloor,t.MaxOnMiss))
        self.world.GetCoverTypeForTarget.assert_not_called()
        self.assertEqual(1,self.visits[native.DESTRUCTIBLE_STATE])

    def test_world_gates(self):
        """Vary the main outcome, raw radius and all three area flags independently of HP."""
        c = self.c
        c.f.visible[:] = [ref(63506)]
        scan = c.scan()
        action = c.a.strike
        effect, template = action.hit, action.GetMyTemplate()
        for hit, miss, radius, fragile, collision, each in product((False,True),(False,True),(0,288),
                                                                    (False,True),(False,True),(False,True)):
            effect.bApplyToWorldOnHit, effect.bApplyToWorldOnMiss = hit, miss
            effect.bApplyWorldEffectsForEachTargetLocation = each
            template.bFragileDamageOnly, template.bCheckCollision = fragile, collision
            action.GetAbilityRadius.return_value = radius
            t = self.reader()
            self.assertEqual((True,0), t.Evaluate(c.victim,self.tile,scan,self.snapshot,1))
            self.assertEqual((15 if hit and radius else 0,15 if miss else 0), (t.MaxOnHit,t.MaxOnMiss))
            self.assertEqual((15 if miss else 0,2,radius,fragile + 2*collision + 4*each),
                             t.ExposureFor(63506,True,0,0,0))
            self.assertEqual(bool((hit and radius or miss) and not fragile),t.bExposedFloor)
            self.assertEqual((3,4), (scan.LossLow,scan.LossHigh))
        self.support.Toughness.bFragile = True
        self.assertTrue(self.assess().bExposedFloor)

    def test_declared_binding(self):
        """Do not infer a weapon, add both lists, mix enemies or turn an invalid value into zero."""
        c = self.c
        action = c.a.strike
        weapon = NS(BaseDamage=cones.component(), BonusWeaponEffects=UCArray(), ExtraDamage=UCArray(),
                    iEnvironmentDamage=7)
        action.SourceWeapon = ref(701)
        c.objects[701] = NS(ObjectID=701,bRemoved=False,OwnerStateObject=ref(63506),GetMyTemplate=lambda:weapon)
        c.a.InventoryItems.append(ref(701))
        c.b.strike.hit.bApplyToWorldOnMiss = False
        t = self.assess()
        self.assertEqual((22,22), (t.MaxOnHit,t.MaxOnMiss))
        self.assertIs(weapon,t.Scan.StrikeAt(0,None,None,0)[2])
        self.assertEqual((0,1,288,0),t.ExposureFor(63507,True,0,0,0))
        action.GetSourceWeapon.assert_called_once()
        action.hit.bIgnoreBaseDamage = True
        self.assertEqual(15,self.assess().MaxOnMiss)
        action.hit.bIgnoreBaseDamage = False
        action.hit.EnvironmentalDamageAmount = 0
        self.assertEqual(7,self.assess().MaxOnMiss)
        for amount in (-1,65536):
            with patch.object(weapon,"iEnvironmentDamage",amount):
                self.assertEqual(-1,t.WorldAmount(action.hit,weapon))
                self.assertEqual(1,self.assess().Missing)
            with patch.object(action.hit,"EnvironmentalDamageAmount",amount):
                self.assertEqual(-1,t.WorldAmount(action.hit,None))
        for value in (float("nan"),float("inf"),-1,1537):
            action.GetAbilityRadius.return_value = value
            partial = self.assess()
            self.assertEqual((1,15,0), (partial.Missing,partial.MaxOnHit,partial.MaxOnMiss))
            self.assertEqual(-1,partial.ExposureFor(63506,False,0,0,0)[0])

    def test_floor_evidence(self):
        """Neither height, a visual actor nor an interrupted column resolves a fall."""
        w = self.world
        with patch.object(w,"GetFloorTileActor",return_value=NS()):
            t = self.assess()
            self.assertEqual((1,0,1,False), (t.FloorKind,t.FloorID,t.LowerZ,t.bExposedFloor))
        for obj,key,value in ((self.state,"bRemoved",True),(self.state,"Health",1),
                              (self.support,"bDeleteMe",True),(self.support,"Toughness",None),
                              (self.support.Toughness,"bInvincible",True),
                              (self.state,"GetVisualizer",lambda:None)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertEqual(0,t.ReadSupport())
        for transition in ("_DamageStarted","_DestructionStarted"):
            self.support.destroyed_states = {transition}
            self.support.IsInState.side_effect = self.support.destroyed_states.__contains__
            self.assertEqual(0,t.ReadSupport())
        self.floors = {1,12}
        t.Destination = tile(26,13,12)
        w.IsFloorTile.reset_mock()
        self.assertEqual(-1,t.ReadLowerZ())
        self.assertEqual(8,w.IsFloorTile.call_count)
        t = self.assess()
        self.assertEqual((-1,-1,False,-1), (t.FloorKind,t.LowerZ,t.bExposedCover,t.DirectionalCover(self.c.a,1)))
        self.floors.add(5)
        with patch.object(w,"TileHasFloorThatIsDestructible",return_value=False), \
                patch.object(w,"GetCoverTypeForTarget",return_value=0):
            t = self.assess()
            self.assertEqual((0,1,False,False,0), (t.FloorKind,t.LowerZ,t.bExposedFloor,t.bExposedCover,
                                                   t.DirectionalCover(self.c.a,1)))

    def test_column_visibility(self):
        """Use production intel rules at each Z and stop before the first obscured tile."""
        body = function_body((CLASSES / "APX_FullIntel.uc").read_text(),"CanPlanAtTile")
        body = body.replace("default.EnableFullIntel","Settings.EnableFullIntel")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.","Visibility.")
        can_plan = compile_fragment("CanPlanAtTile","UnitState,Tile",body,
                                    dict(XWORLD=self.world,Settings=self.cover.Full,Visibility=self.fx.visibility))
        self.c.victim.ControllingPlayer = ref(77)
        self.fx.visibility.CanSquadSeeLocation.side_effect = lambda player,p:player == 77 and p.Z >= 4
        self.c.f.intel.CanPlanAtTile = can_plan
        self.cover.Full.EnableFullIntel = False
        self.assertEqual(-1,self.assess().LowerZ)
        self.assertEqual([5,4],[call.args[0].Z for call in self.world.IsFloorTile.call_args_list])
        self.c.scan(tile(26,13,1),valid=False)
        self.cover.Full.EnableFullIntel = True
        self.assertEqual(1,self.assess().LowerZ)
        self.assertFalse(can_plan(self.c.victim,tile(26,13,-1)))

    def add_prop(self, key, *, ready=False):
        """Install one real event outside the box and two overlapping events for the same ID."""
        low, high = tile(25,12,5), tile(27,14,5)
        first = self.fx.radial()
        event = self.fx.radial(low,high)
        obj,_ = self.fx.destructible(key,first,event,event,ready=ready)
        obj.TileLocation = self.tile
        self.c.history.rows[native.DESTRUCTIBLE_STATE].append(obj)
        return obj

    def test_props(self):
        """Share actual bounds with #54, keep fuses separate and reuse paths and source work."""
        self.add_prop(41,ready=True)
        self.add_prop(42)
        self.add_prop(43)
        snap = self.snapshot
        observed = Mock(wraps=self.cover.ObjectOpportunity)
        with patch.dict(self.cover.PossibleBlastSource.__globals__, ObjectOpportunity=observed):
            t = self.assess()
            observed.assert_called_once_with(self.c.victim,42,self.tile,snap)
        self.assertEqual((True,42,15,True), (t.bReadyBlast,t.PossibleBlastID,t.MaxOnHit,t.bExposedFloor))
        self.assertEqual([42,42,42,43,43,43],snap.FutureIDs)
        self.assertEqual((510,12,[42]), (snap.RemainingAbilities,snap.RemainingPaths,snap.ThreatenedIDs))
        self.assertEqual(42,self.assess(tile(26,14,5)).PossibleBlastID)
        self.assertEqual((510,12), (snap.RemainingAbilities,snap.RemainingPaths))
        outside = self.assess(tile(26,13,1))
        self.assertEqual((False,0), (outside.bReadyBlast,outside.PossibleBlastID))
        self.assertEqual(7,self.visits[native.DESTRUCTIBLE_STATE])

    def test_budgets_and_visibility(self):
        """A last check may reveal a ready blast even when a dormant forecast is exhausted."""
        self.add_prop(41,ready=True)
        self.add_prop(42)
        c = self.c
        scan = c.scan()
        t = self.reader()
        self.assertEqual((False,0),t.Evaluate(c.victim,self.tile,scan,self.snapshot,0))
        self.assertEqual(0,self.visits[native.DESTRUCTIBLE_STATE])
        self.assertFalse(t.bReady)
        self.cover.ReadDecisionExplosionBounds(c.victim,UCArray(),self.snapshot)
        self.snapshot.RemainingAbilities = 0
        self.assertEqual((True,0),t.Evaluate(c.victim,self.tile,scan,self.snapshot,1))
        self.assertEqual((True,-1,[42]), (t.bReadyBlast,t.PossibleBlastID,self.snapshot.UnresolvedIDs))
        self.assertEqual(-1,self.assess().PossibleBlastID)
        self.fx.visibility.CanSquadSeeLocation.return_value = False
        self.cover.Full.EnableFullIntel = True
        self.snapshot = new_snapshot()
        hidden = self.assess()
        self.assertEqual((False,0), (hidden.bReadyBlast,hidden.PossibleBlastID))
        self.assertEqual(512,self.snapshot.RemainingAbilities)

    def test_same_frame(self):
        """Reject foreign and obsolete scans, including replacement during a world read."""
        c = self.c
        t = self.assess()
        old = t.Scan
        self.assertEqual((False,2),t.Evaluate(c.victim,self.tile,old,self.snapshot,2))
        self.assertEqual((-1,-1,-1,0),t.ExposureFor(63506,False,1,1,1))
        for actor,where in ((c.objects[63474],self.tile),(c.victim,tile(26,13,1))):
            self.assertFalse(old.Matches(actor,where))
            self.assertEqual((False,2),self.reader().Evaluate(actor,where,old,self.snapshot,2))
        with patch.object(c.f.intel,"CanPlanAtTile",return_value=False):
            self.assertEqual((False,2),self.reader().Evaluate(c.victim,self.tile,old,self.snapshot,2))
        changed = self.assess()
        c.frame = Mock(HistoryIndex=7)
        self.assertEqual((-1,-1,-1,0),changed.ExposureFor(63506,True,0,0,0))
        self.assertEqual((None,None,None,-1),old.StrikeAt(0,None,None,0))
        self.assertEqual(-2,self.assess(valid=False).PossibleBlastID)
        self.snapshot = new_snapshot()

        def replace_frame(_):
            """Emulate a same-index reload during a native map query."""
            c.frame = Mock(HistoryIndex=7)
            return self.support

        self.world.GetFloorTileActor.side_effect = replace_frame
        self.assertFalse(self.assess(valid=False).bReady)

    def test_read_only(self):
        """Keep nominal scenery isolated from current enemy resources, state edits and dispatch."""
        self.assertNotRegex(SOURCE, r"\b(?:ApplyEffectToWorld|ApplyEffect|TakeDamage|ModifyStateObject|"
                                    r"CreateNewStateObject|GetGameRulesCache_Unit|Cooldown|Ammo|LoadedAmmo|"
                                    r"iCharges|ActionPoints|CanAfford|Rand|SYNC_RAND|ScythingClaws|Faceless)\b")


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class TerrainSDK(unittest.TestCase):
    """Check stock branches and native interfaces beyond the contact and melee contracts."""

    source = cones.ConeContracts.source

    def test_outcome_channels(self):
        """The unit result can differ from the main hit used to gate world damage."""
        ability = self.source("X2Ability")
        fill = function_body(ability,"TypicalAbility_FillOutGameState")
        self.assertIn("AbilityContext.ResultContext.MultiTargetHitResults[TargetIndex]",fill)
        for channel in ("AbilityTargetEffects","AbilityMultiTargetEffects"):
            self.assertRegex(fill,rf"ApplyEffectsToWorld\([^;]*AbilityTemplate\.{channel},")
        target = function_body(ability,"ApplyEffectsToTarget")
        world = function_body(ability,"ApplyEffectsToWorld")
        self.assertIn("ApplyData.AbilityResultContext.HitResult = Result",target)
        self.assertIn("Effects[EffectIndex].ApplyEffect(",target)
        self.assertNotIn("MultiTargetHitResults",world)
        effect = self.source("X2Effect")
        for result in ("Hit","Miss"):
            self.assertIn(f"IsHitResult{result}(AbilityContext.ResultContext.HitResult)",world)
            self.assertIn(f"bApplyToWorldOn{result} && b{result}",world)
            self.assertIn(f"bApplyOn{result} && b{result}",target)
            self.assertIn(f"bApplyToWorldOn{result}=true",effect)
        self.assertIn("bApplyOnMiss=false",effect)
        self.assertNotIn("ApplyEffectToWorld(",function_body(effect,"ApplyEffect"))

    def test_world_shape_and_support(self):
        """Confirm item term, actual raw radius, location precedence, fragile filter and column reads."""
        body = function_body(self.source("X2Effect_ApplyWeaponDamage"),"ApplyEffectToWorld")
        self.assertIn("SourceItemStateObject != none || EnvironmentalDamageAmount > 0",body)
        self.assertIn("DamageAmount += SourceItemStateObject.GetItemEnvironmentDamage()",body)
        self.assertIn("iEnvironmentDamage",function_body(self.source("XComGameState_Item"),"GetItemEnvironmentDamage"))
        self.assertIn("AbilityRadius > 0.0f || AbilityContext.ResultContext.HitResult == eHit_Miss",body)
        self.assertIn("DamageAmount > 0",body)
        self.assertLess(body.index("HitLocationsArray = ApplyEffectParameters.AbilityResultContext.ProjectileHitLocations"),
                        body.index("HitLocationsArray = ApplyEffectParameters.AbilityInputContext.TargetLocations"))
        for token in ("bApplyWorldEffectsForEachTargetLocation", "HitLocationCount = 1", "bCheckCollision",
                      "VisibleTargetedTiles", "VisibleNeighborTiles", "bFragileDamageOnly",
                      "DamageEvent.DamageRadius = AbilityRadius","DamageEvent.bRadialDamage = AbilityRadius > 0"):
            self.assertIn(token,body)
        self.assertIn(").ConeLength",function_body(self.source("XComGameState_Ability"),"GetAbilityRadius"))
        self.assertIn("!bFragile && DamageEvent.bAffectFragileOnly",
                      function_body(self.source("XComDestructibleActor"),"ApplyDamageToMe"))
        data = self.source("XComWorldData")
        for token in ("IsFloorTile","GetFloorTileActor","TileHasFloorThatIsDestructible","GetCoverTypeForTarget"):
            self.assertRegex(data,rf"native [^\n;]+\b{token}\(")
