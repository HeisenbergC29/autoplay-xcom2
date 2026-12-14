"""Exercise #406 through the retained attack and route in the real last-soldier controller."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import test_last_soldier as last
import test_reload_reserve_v58 as reloads
from test_live_unit_stats import UCArray
from test_aid_timing import ref


class LastMeleeTests(unittest.TestCase):
    """Use one controlled native attack and the same blue alternative in both rankings."""

    def setUp(self):
        """One wounded actor, an empty primary, a close hostile and a move still inside its reach."""
        self.f = f = last.LastSoldierTests()
        f.setUp()
        f.two_points()
        f.template.AbilityTargetStyle.Class = 'X2AbilityTarget_MovingMelee'
        f.template.TargetingMethod = NS(default=NS(ProvidesPath=True))
        f.aim.Class = 'X2AbilityToHitCalc_StandardMelee'
        f.aim.bMeleeAttack = True
        f.hit.Class = 'X2Effect_ApplyWeaponDamage'
        f.chance = 103
        f.low, f.high, f.stats['hp'] = 5, 7, 5
        f.enemy.TileLocation = 9
        f.own.GetItemInSlot = lambda _:self.primary
        f.planner.GetMeleeThreatReach = lambda *_:13.24
        self.attack = [10, 11]
        f.risks.update({10:60, 11:52, 13:47, 16:40})

        self.install_offers()

    def install_offers(self):
        """Use real AP projection, reload verification and native-like cache and path doubles."""
        f = self.f
        self.reloads = r = reloads.ReloadReserveTests()
        r.setUp()
        self.primary = r.weapon()
        self.primary.Ammo = 0
        self.refill = r.reload()
        self.refill.bRemoved = False
        self.refill.GetSourceWeapon = lambda:self.primary
        f.own.GetTeam = lambda:"XCom"
        f.item.ObjectID = 71
        f.item.bRemoved = False
        f.shot.SourceWeapon = ref(71)
        f.enemy.bRemoved = False
        f.objects.update({120:self.refill, 71:f.item, self.primary.ObjectID:self.primary})
        self.reload_offer = r.caches[1][0]
        self.reload_offer.AvailableTargets[0].AdditionalTargets = UCArray()
        self.offers = UCArray([f.action, self.reload_offer])
        self.epoch = f.current
        self.ready = set()
        self.effects = (0,0)
        self.valid = True
        f.t.TACTICALRULES = NS(GetGameRulesCache_Unit=self.cache)
        f.t.eInvSlot_PrimaryWeapon = "Primary"
        f.t.X2Effect_ApplyWeaponDamage = lambda x:x
        f.t.APX_ExplosiveCoverKnowledge = NS(ReadDecisionExplosionBounds=lambda u,b,s:b.extend(self.ready),
                                              IsInReadyExplosionBounds=lambda t,b:t in b)
        f.combat.ReloadAbilities = r.defaults.ReloadAbilities
        f.combat.FindSelfTarget = r.helpers["FindSelfTarget"]
        f.combat.ReadReloadPointCost = r.helpers["ReadReloadPointCost"]
        f.combat.ScoreEmptyReload = r.env["ScoreEmptyReload"]
        f.combat.HasRequiredMeleePath = self.native_path
        f.combat.IsReclaimableControlledSquadmate = lambda *_:False
        f.combat.GetKnownSourceBenefits = lambda *_:self.effects
        f.planner.ExposureRisk = self.exposure
        f.t.APX_ActionEconomy.ProjectAfterAction = self.project

    def cache(self, owner, data):
        """Supply the installed offers from a controlled history frame."""
        data.LastUpdateHistoryIndex = self.epoch
        data.UnitObjectRef = owner
        data.AvailableActions = self.offers
        return True

    def native_path(self, soldier, *args):
        """Supply an already guarded stock path, including the stationary case."""
        return self.valid, 0, self.attack[-1] if self.attack else soldier.TileLocation, UCArray(self.attack)

    def exposure(self, soldier, tile, known, *_):
        """Model per-tile risk separately from the chance to remove one hostile."""
        return self.f.risks[tile] if known else 0

    def project(self, ability, soldier, output, from_remaining=False):
        """Write back the typed AP list including the second step of a paid combination."""
        ok, points = self.f.project(ability, soldier, self.f.t.MakePoints(output), from_remaining)
        output[:] = points
        return ok

    def choose(self, attack=57, move=62, **changes):
        """Run capture, ordinary ranking and last-combatant reconsideration before dispatch."""
        return last.controller_decision(self.f.t, ShotScore=attack, Score=move, **changes)

    def test_move_still_inside_lethal_reach(self):
        """The lower initial attack score can win when withdrawal still permits a lethal reply."""
        choice = self.choose()
        self.assertFalse(choice[0])
        self.assertEqual(57, choice[2])
        self.assertEqual([], choice[1])

    def test_actual_escape_without_a_likely_elimination(self):
        """A low-damage strike cannot outrank genuine relief simply because it is available."""
        self.escape()
        self.assertTrue(self.choose(move=51)[0])

    def escape(self):
        """A low damage strike would leave the opponent in reach, retreat would not."""
        self.f.stats['hp'] = 14
        self.f.planner.GetMeleeThreatReach = lambda *_:5
        self.f.risks[16] = 10

    def add_peer(self):
        """One additional visible hostile can answer at the melee endpoint only."""
        f = self.f
        peer = last.soldier(55, -1)
        peer.bRemovedFromPlay = False
        peer.IsMeleeOnly = lambda:True
        f.objects[55] = peer
        f.visible.AddItem(ref(55))
        f.known.append(ref(55))
        f.planner.ExposureRisk = lambda u,t,known,*_: f.risks[t] if known.Find("ObjectID",50)!=-1 else 12

    def test_adjacent_second_slot_and_aim_over_100(self):
        """A zero-step attack at index one retains the same target and a bounded outcome."""
        self.attack = []
        self.f.action.AvailableTargets.insert(0, NS(PrimaryTarget=ref(80), AdditionalTargets=UCArray()))
        self.assertFalse(self.choose(BestTargetIndex=1)[0])
        kind, data = self.f.markers[0]
        self.assertEqual('last_soldier', kind)
        for part in ('attack_kind=melee', 'raw_aim=103', 'hit=100', 'full_hit=100',
                     'strike_tiles=0', 'move_replies=1', 'strike_replies_estimate=0',
                     'reason=remove_reply', 'enemy_readiness=unknown'):
            self.assertIn(part, data)
        self.assertEqual(1.0, self.f.t.FinishChance)

    def test_partial_crit_only_and_shield(self):
        """Graze does not become a full hit and a crit does not consume two shares."""
        def breakdown(target, result):
            """Separate critical outcomes and grazes in one native preview."""
            result.ResultTable = {'success':55, 'crit':15, 'graze':20}
            return 90
        self.f.shot.GetShotBreakdown = breakdown
        self.f.stats.update(hp=6, shield=1)
        self.f.enemy.GetArmorMitigationForUnitFlag = lambda:1
        self.assertTrue(self.choose()[0])
        self.assertEqual((70, 4, 6, 7), (self.f.t.FullHit, self.f.t.Low, self.f.t.High, self.f.t.TargetHealth))
        self.assertAlmostEqual(0.10, self.f.t.FinishChance)
        self.assertAlmostEqual(0.90, self.f.t.StrikeReplies)
        self.assertAlmostEqual(46.8, self.f.t.ExpectedRisk)

    def test_second_enemy_still_present_after_a_finish(self):
        """Exchanging one lethal reply for another does not earn an automatic promotion."""
        self.add_peer()
        self.assertTrue(self.choose()[0])
        self.assertEqual((1, 1, 12), (self.f.t.MoveReplies, self.f.t.StrikeReplies, self.f.t.ExpectedRisk))

    def test_active_source_breaks_a_tie_without_rescoring(self):
        """Removing an active link can help even with another surviving threat."""
        self.add_peer()
        self.effects = (1, 0)
        self.assertEqual((False, [], 57, '', ''), self.choose())
        self.assertEqual("remove_controller", self.f.t.Reason)
        self.assertIn("released_if_kill=1", self.f.markers[0][1])
        self.assertEqual(1, self.f.t.StrikeReplies)

    def test_close_contest_only(self):
        """Do not erase a large existing penalty for an otherwise risky attack."""
        self.assertTrue(self.choose(attack=42)[0])
        self.assertEqual("keep_ranking", self.f.t.Reason)

    def test_unverified_path_or_step_risk(self):
        """A blocked native path and a dangerous intermediate tile each prevent promotion."""
        self.valid = False
        self.assertTrue(self.choose()[0])
        self.assertEqual("melee_path", self.f.t.Reason)
        self.setUp()
        self.attack = [10, 12, 11]
        self.f.risks[12] = 80
        self.assertTrue(self.choose()[0])
        self.assertEqual(80, self.f.t.StrikePeak)

    def test_hazards_on_both_routes(self):
        """Both intermediate steps and both known pending blast endpoints are guarded."""
        for tile in (11, 12, 13, 16):
            with self.subTest(tile=tile):
                self.setUp()
                self.attack = [10,12,11]
                self.f.risks[12] = 41
                if tile in (11,16):
                    self.ready.add(tile)
                else:
                    self.f.hazards.add(tile)
                self.assertTrue(self.choose()[0])
                self.assertEqual('pending_blast' if self.ready else 'route_hazard', self.f.t.Reason)

    def test_unknown_peer_and_observed_reaction(self):
        """Missing reply evidence and a visible armed reaction preserve the initial winner."""
        self.f.planner.GetMeleeThreatReach = lambda *_:-1
        self.assertTrue(self.choose()[0])
        self.assertEqual(("unknown_reply", -1, -1), (self.f.t.Reason,self.f.t.MoveReplies,self.f.t.StrikeReplies))
        self.setUp()
        self.add_peer()
        self.f.objects[55].IsMeleeOnly = lambda:False
        self.f.aid.SawArm.return_value = True
        self.assertTrue(self.choose()[0])
        self.assertEqual("observed_reaction",self.f.t.Reason)

    def test_stale_epoch_and_changed_action_slot(self):
        """Never borrow an attack from an older cache or a different primary target."""
        self.epoch -= 1
        self.assertTrue(self.choose()[0])
        self.assertEqual(("stale_offer", -1), (self.f.t.Reason,self.f.t.FinishChance))
        self.setUp()
        self.offers[0] = NS(**vars(self.f.action))
        self.offers[0].AvailableTargets = UCArray([NS(PrimaryTarget=ref(72), AdditionalTargets=UCArray())])
        self.assertTrue(self.choose()[0])
        self.assertEqual("stale_offer", self.f.t.Reason)

    def test_world_and_history_rebuild_abandon_this_dispatch(self):
        """A stale preview invalidates even the original choice for this pass."""
        self.f.planner.ExposureRisk = self.f.rebuild_world
        self.assertIsNone(self.choose())
        self.assertTrue(self.f.t.bStaleMelee)
        self.setUp()
        def invalidate(*args):
            """Advance history while the exposure forecast is being read."""
            self.f.current += 1
            return self.exposure(*args)
        self.f.planner.ExposureRisk = invalidate
        self.assertIsNone(self.choose())
        self.assertTrue(self.f.t.bStaleMelee)

    def test_urgent_priorities_and_illegal_attack(self):
        """The new path comparison cannot take an urgent decision or a blocked attack."""
        self.assertTrue(self.choose(bAnyReadyObjective=True)[0])
        self.assertFalse(self.f.t.bMelee)
        self.setUp()
        self.f.t.CanUseAction = lambda *_:False
        self.assertTrue(self.choose()[0])
        self.assertFalse(self.f.markers)

    def test_paid_move_first_both_orders_checked_without_spending(self):
        """When both orders work, get out of reach first and keep AP untouched."""
        self.escape()
        self.assertEqual((True, self.f.route, 51, 'mission', 'route'), self.choose(move=51))
        self.assertEqual((1, True, True, False), (self.f.t.ReloadAP, self.f.t.bMoveThenReload,
                                                 self.f.t.bReloadThenMove, self.f.t.bReloadFirst))
        self.assertEqual(['standard','standard'],self.f.own.ActionPoints)
        self.assertEqual(0,self.primary.Ammo)

    def test_only_reload_first_can_pay_move(self):
        """Spending the specific move point first would invalidate this paid refill."""
        self.escape()
        self.f.two_points('move')
        self.refill.GetMyTemplate().AbilityCosts[0] = self.reloads.cost(types=('move',))
        self.assertEqual((False, [], 35, '', ''),self.choose(move=51))
        self.assertEqual((False, True, True), (self.f.t.bMoveThenReload,
                                               self.f.t.bReloadThenMove, self.f.t.bReloadFirst))
        self.assertEqual(['standard','move'],self.f.own.ActionPoints)

    def test_only_move_first_can_pay_refill(self):
        """A reload that spends standard first would strand the mover."""
        self.escape()
        self.f.two_points('runandgun')
        self.refill.GetMyTemplate().AbilityCosts[0] = self.reloads.cost(types=('runandgun','standard'))
        self.assertTrue(self.choose(move=51)[0])
        self.assertEqual((True,False,False),(self.f.t.bMoveThenReload,self.f.t.bReloadThenMove,self.f.t.bReloadFirst))
        self.assertEqual(['standard','runandgun'],self.f.own.ActionPoints)

    def test_free_reload_selects_one_current_action_only(self):
        """A verified free refill can precede escape and requires a fresh decision afterwards."""
        self.escape()
        self.refill.GetMyTemplate().AbilityCosts[0] = self.reloads.cost(free=True)
        self.assertEqual((False, [], 35, '', ''),self.choose(move=51))
        self.assertEqual(0, self.f.t.ReloadAP)
        self.assertTrue(self.f.t.bReloadFirst)
        self.assertIs(self.reload_offer, self.f.t.ReloadAction)
        self.assertIn('reason=reload_before_escape',self.f.markers[0][1])
        self.assertEqual(1,last.DECISION.count("ActivateAbility_ReturnContext("))
        self.assertEqual(1,last.DECISION.count("GameStateMoveUnitSingle("))

    def test_no_invented_reload(self):
        """Partial magazines, duplicate offers and non-self targets cannot justify either order."""
        for altered in ('ammo','duplicate','target','cost'):
            with self.subTest(altered=altered):
                self.setUp()
                self.escape()
                if altered == 'ammo':
                    self.primary.Ammo = 1
                elif altered == 'duplicate':
                    self.offers.AddItem(self.reload_offer)
                elif altered == 'target':
                    self.reload_offer.AvailableTargets[0].PrimaryTarget = ref(3)
                else:
                    self.refill.GetMyTemplate().AbilityCosts[0].bMoveCost = True
                self.assertEqual((False, [], 57, '', ''),self.choose(move=51))
                self.assertFalse(self.f.t.bReloadThenMove or self.f.t.bMoveThenReload)

    def test_reload_veto_in_either_order(self):
        """The final action-use guard applies to both refill-dependent promotions."""
        for free in (False,True):
            with self.subTest(free=free):
                self.setUp()
                self.escape()
                self.refill.GetMyTemplate().AbilityCosts[0] = self.reloads.cost(free=free)
                self.f.t.CanUseAction = lambda s,a,i:a.AbilityObjectRef.ObjectID != 120
                self.assertEqual((False, [], 57, '', ''),self.choose(move=51))
                self.assertEqual('recheck_failed',self.f.t.Reason)
                self.assertFalse(self.f.t.bReloadFirst)

    def test_one_point_no_two_paid_actions(self):
        """One standard point still allows a strike, with neither paid combination."""
        self.f.own.ap = 1
        self.f.own.ActionPoints = UCArray(['standard'])
        self.assertFalse(self.choose()[0])
        self.assertEqual('remove_reply', self.f.t.Reason)
        self.assertEqual((0,False,False), (self.f.t.RemainingAP, self.f.t.bMoveThenReload,
                                         self.f.t.bReloadThenMove))

    def test_unknown_impact_and_retained_points(self):
        """An unknown hit table, multiple effects or a retained AP require ordinary ranking."""
        self.f.chance = 0
        self.assertTrue(self.choose()[0])
        self.assertEqual("melee_preview",self.f.t.Reason)
        self.setUp()
        self.f.template.AbilityTargetEffects.AddItem(self.f.hit)
        self.assertTrue(self.choose()[0])
        self.assertEqual("melee_shape",self.f.t.Reason)
        self.setUp()
        self.f.template.AbilityCosts[0] = self.reloads.cost()
        self.assertTrue(self.choose()[0])
        self.assertEqual("melee_cost",self.f.t.Reason)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class LastMeleeSDK(unittest.TestCase):
    """Check stock contracts independent of the translated planner tests."""

    def source(self, name, package="XComGame"):
        """Read a class from the installed private source tree."""
        root = last.CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"]))
        return (root / package / "Classes" / (name + ".uc")).read_text(encoding="latin-1")

    def test_stock_attack_contract(self):
        """The supported single impact ends normal AP and uses the SDK moving target."""
        body = last.function_body(self.source('X2Ability_RangerAbilitySet'), 'AddSwordSliceAbility')
        for field in ('X2AbilityTarget_MovingMelee','X2TargetingMethod_MeleePath',
                      'X2AbilityToHitCalc_StandardMelee', 'ActionPointCost.iNumPoints = 1',
                      'ActionPointCost.bConsumeAllPoints = true', 'X2Effect_ApplyWeaponDamage'):
            self.assertIn(field,body)
        self.assertEqual(1,body.count('Template.AddTargetEffect('))
        calc = self.source("X2AbilityToHitCalc_StandardMelee")
        self.assertIn("extends X2AbilityToHitCalc_StandardAim",calc)
        self.assertIn("bMeleeAttack=true",calc)

    def test_default_path_and_target(self):
        """The native no-supplied-path branch builds the first selected destination."""
        body = last.function_body(self.source('XComGameStateContext_Ability'), 'ActivateAbility_Internal')
        self.assertLess(body.index('SelectAction.PathTiles.Length == 0'),body.index('SelectAttackTile('))
        self.assertLess(body.index('SelectAttackTile('),body.index('BuildPathToTile(MeleeDestinations[0]'))

    def test_forecast_contract(self):
        """Raw aim precedes capping and separate critical and graze results."""
        body = last.function_body(self.source('X2AbilityToHitCalc'), 'FinalizeHitChance')
        cap = body.index("min(m_ShotBreakdown.ResultTable[eHit_Success], 100)")
        self.assertLess(body.index("FinalHitChance = m_ShotBreakdown.ResultTable[eHit_Success]"),cap)
        self.assertLess(cap,body.index("ResultTable[eHit_Success] -= m_ShotBreakdown.ResultTable[eHit_Crit]"))
        self.assertLess(cap,body.index("ResultTable[eHit_Success] -= FinalGraze"))
        preview = last.function_body(self.source("XComGameState_Ability"), "NormalDamagePreview")
        self.assertIn("TargetEffects[i].GetDamagePreview(",preview)
        self.assertIn("AllowsShield",preview)

    def test_reload_override_and_epoch(self):
        """The stock game can evaluate an upgrade during activation and tracks cache age."""
        body = last.function_body(self.source("X2Ability_DefaultAbilitySet"),"ReloadAbility_BuildGameState")
        self.assertIn(".FreeReloadCostFn(", body)
        cache = last.function_body(self.source("X2TacticalGameRuleset"),"GetGameRulesCache_Unit")
        self.assertIn("LastUpdateHistoryIndex == CurrentHistoryIndex",cache)
        self.assertNotIn(".FreeReloadCostFn(",last.SOURCE)

    @unittest.skipUnless(os.environ.get("APX_GAME_DLC_ROOT") and os.environ.get("APX_GAME_CONFIG_ROOT"),
                         "requires private game and DLC config")
    def test_legacy_loadout_binds_secondary(self):
        """Trace the installed Legacy loadout without hard-coding it into the planner."""
        config = Path(os.environ["APX_GAME_DLC_ROOT"]) / "TLE/Config"
        items = (config/"XComGameData.ini").read_text(encoding='latin-1')
        skills = (config/"XComClassData.ini").read_text(encoding='latin-1')
        self.assertRegex(items,r'NarrativeCentral_Loadout.*TLE_Sword_CV')
        self.assertRegex(skills,r'AbilityName="SwordSlice".*eInvSlot_SecondaryWeapon')
        template = last.function_body(self.source("X2Item_TLE_Weapons","TLE"),"CreateTLE1Sword")
        self.assertIn("RANGERSWORD_CONVENTIONAL_BASEDAMAGE",template)
        base = Path(os.environ['APX_GAME_CONFIG_ROOT']) / 'DefaultGameData_WeaponData.ini'
        self.assertIn("rangersword_conventional_basedamage=",base.read_text(encoding='latin-1').lower())
        self.assertNotIn("SwordSlice",last.SOURCE)
