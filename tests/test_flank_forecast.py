"""Exercise the nominal move-and-follow-up reader with controlled native geometry."""
import math
import re
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import CHECKS, function_body


SOURCE = CLASSES / "APX_FlankForecast.uc"


def compile_reader(source, name, args, env):
    """Translate the actual reader plus its stock type and scalar out boundaries."""
    body = function_body(source, name)
    for uc, fixture in (
        ("APX_SquadPlanner", "Squad"), ("APX_FullIntel", "Intel"),
        ("APX_MissionPlanner", "Mission"), ("APX_EnemyKnowledge", "Knowledge"),
    ):
        body = body.replace(f"class'{uc}'.static.", f"{fixture}.")
    body = body.replace("class'X2CharacterTemplateManager'.default.", "Character.")
    body = re.sub(r"class'(\w+)'", r'"\1"', body)
    body = re.sub(r"foreach ([\w.]+)\((\w+)\)", r"for \2 in \1", body)
    if name == "ReadCost":
        body = re.sub(r"return (Unknown|Blocked|Supported);", r"return (\1, Points);", body)
    if name == "ReadMovementCost":
        body = re.sub(r"return (Unknown|Blocked);", r"return (\1, Points);", body)
    if name == "FindProbeActions":
        body = body.replace("CostStatus = ReadCost(", "CostStatus, Points = ReadCost(")
        body = re.sub(r"return (true|false);", r"return (\1, Move, Shot);", body)
    if name == "Assess":
        body = body.replace("EffectFlags = 0;", "EffectFlags = 0; Visibility = MakeVisibility();")
        body = body.replace("CostStatus = ReadMovementCost(", "CostStatus, MovePoints = ReadMovementCost(")
        body = body.replace("CostStatus = ReadCost(", "CostStatus, ActionPointsNeeded = ReadCost(")
        body = re.sub(r"return (Unknown|Blocked|Supported|CostStatus);",
                      r"return (\1, EffectFlags, ShotCoverLevel, PostMoveAP);", body)
    return compile_fragment(name, args, body, env)


class FlankForecastTests(unittest.TestCase):
    """Model the fresh-turn AP budget without supplying any enemy readiness flags."""

    def setUp(self):
        """Create one visible foe, two endpoints and the installed stock-style templates."""
        self.source = CHECKS.without_comments(SOURCE.read_text(encoding="utf-8-sig"))
        self.history_index = 7
        self.origin, self.firing, self.target = 0, 6, 12
        self.path = UCArray([self.origin, 2, self.firing])
        self.standard_ap = NS(StandardActionPoint="standard", StandardActionsPerTurn=2)
        self.movement_cost = self.cost(bMoveCost=True)
        self.action_cost = self.cost(iNumPoints=1)
        self.ranged_damage = NS(Class="X2Effect_ApplyWeaponDamage",
                                EffectDamageValue=NS(Damage=0), bIgnoreBaseDamage=False)
        self.move_template = self.template(
            self.movement_cost, Hostility="move", AbilityTargetStyle=NS(Class="X2AbilityTarget_Path"))
        self.action_template = self.template(self.action_cost, AbilityTargetEffects=UCArray([self.ranged_damage]))
        self.weapon = NS(BaseDamage=NS(Damage=4), iTypicalActionCost=0)
        self.item = NS(bRemoved=False, OwnerStateObject=NS(ObjectID=2), GetMyTemplate=lambda: self.weapon)
        self.movement = NS(ObjectID=20, bRemoved=False, OwnerStateObject=NS(ObjectID=2),
                           GetMyTemplate=lambda: self.move_template)
        self.action = NS(ObjectID=21, bRemoved=False, OwnerStateObject=NS(ObjectID=2),
                         SourceWeapon=NS(ObjectID=30), GetMyTemplate=lambda: self.action_template)
        self.enemy = NS(ObjectID=2, TileLocation=self.origin, GetMyTemplate=lambda: NS(UnitSize=1),
                        IsAlive=lambda: True, IsIncapacitated=lambda: False, bRemovedFromPlay=False,
                        IsMeleeOnly=lambda: False, Abilities=UCArray([NS(ObjectID=20), NS(ObjectID=21)]),
                        InventoryItems=UCArray([NS(ObjectID=30)]),
                        GetCurrentStat=Mock(return_value=6.0))
        self.own = NS(ObjectID=1, IsEnemyUnit=lambda other: other is self.enemy,
                      GetMyTemplate=lambda: NS(bCanTakeCover=True))
        self.objects = {1:self.own, 2:self.enemy, 20:self.movement, 21:self.action, 30:self.item}
        self.history = NS(GetCurrentHistoryIndex=lambda: self.history_index,
                          GetGameStateForObjectID=lambda key, *args: self.objects.get(key))
        self.sight = Mock(return_value=True)
        self.cover = Mock(return_value=0)
        self.known = UCArray([NS(ObjectID=2)])
        self.env = self.readers()

    def cost(self, **changes):
        """Represent exact stock action-point declarations independently of live AP."""
        defaults = dict(Class="X2AbilityCost_ActionPoints", iNumPoints=0, bMoveCost=False,
                        bAddWeaponTypicalCost=False, bFreeCost=False, bConsumeAllPoints=False,
                        AllowedTypes=UCArray(["standard"]))
        return NS(**(defaults | changes))

    def template(self, cost, **changes):
        """Declare a player-triggered, normally direct action with configurable effects."""
        defaults = dict(Hostility="offensive", AbilityCosts=UCArray([cost]),
                        AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_StandardAim", bMeleeAttack=False,
                                           bIndirectFire=False, bReactionFire=False, bMultiTargetOnly=False),
                        AbilityTargetStyle=NS(Class="X2AbilityTarget_Single"), AbilityMultiTargetStyle=None,
                        AbilityTargetEffects=UCArray(), AbilityShooterEffects=UCArray(),
                        AbilityMultiTargetEffects=UCArray())
        return NS(**(defaults | changes))

    def readers(self):
        """Compile the real methods, with visibility, state and installed classes as doubles."""
        names = {
            "SourceTemplate": "Enemy,Ability,HistoryIndex",
            "ReadCost": "Template,Weapon,MovePoints,Points",
            "ReadEffectFlags": "Effects,Weapon",
            "IsInstalled": "Enemy,Ability,HistoryIndex",
            "AuthorizedPair": "OwnUnit,Enemy,HistoryIndex,ObservedEnemies=UCArray()",
            "AuthorizedCandidate": "OwnUnit,Enemy,Move,Action,HistoryIndex,ObservedEnemies=UCArray()",
            "SupportsPlainMove": "Template",
            "ReadMovementCost": "Enemy,Move,PathCost,StandardPoints,Points",
            "IsDirectShot": "Template,EffectFlags",
            "FindProbeActions": "OwnUnit,Enemy,HistoryIndex,ObservedEnemies,Move,Shot",
            "Assess": "OwnUnit,Enemy,Move,Action,HistoryIndex,FiringTile,TargetTile,Path,PathCost,"
                      "PathEvidence,FollowUpEvidence,EffectFlags,ShotCoverLevel,ObservedEnemies=UCArray(),PostMoveAP=-1",
        }
        env = dict(Unknown=-1, Blocked=0, Supported=1, Damage=8, Character=self.standard_ap,
                   FCeil=math.ceil, Max=max, MakeVisibility=NS,
                   XCOMHISTORY=self.history, XWORLD=NS(CanSeeTileToTile=self.sight),
                   TACTICALRULES=NS(GetLocalClientPlayerObjectID=lambda:77),
                   Squad=NS(IsLocalSoldier=lambda actor, owner: actor is self.own and owner == 77),
                   Intel=NS(GetKnownEnemies=lambda _, out:out.extend(self.known),
                            CanPlanAtTile=lambda _, tile:tile >= 0),
                   Knowledge=NS(EffectCapabilities=lambda effect:getattr(effect, "Flags", 0),
                                AreaStyleCapability=lambda style:2 if style else 0,
                                HasPlayerInputTrigger=lambda _:True),
                   Mission=NS(AdvanceCoverLevel=self.cover),
                   eReturnType_Reference="reference", eStat_Mobility="mobility",
                   eHostility_Movement="move", eHostility_Offensive="offensive", eHostility_Defensive="defensive",
                   INDEX_NONE=-1,
                   XComGameState_Ability=lambda ability:ability,
                   XComGameState_Item=lambda item:item, X2WeaponTemplate=lambda tpl:tpl,
                   X2AbilityCost_ActionPoints=lambda cost:cost,
                   X2Effect_ApplyWeaponDamage=lambda effect:effect
                       if getattr(effect, "Class", "") in ("X2Effect_ApplyWeaponDamage", "X2Effect_Shredder") else None,
                   X2AbilityToHitCalc_StandardAim=lambda aim:aim
                       if getattr(aim, "Class", "") == "X2AbilityToHitCalc_StandardAim" else None)
        for name, args in names.items():
            env[name] = compile_reader(self.source, name, args, env)
        return env

    def assess(self, *, path_cost=6, path_evidence=1, action_evidence=1, history=7):
        """Use the public reader entry with geometry evidence from the selected snapshot."""
        return self.env["Assess"](self.own, self.enemy, self.movement, self.action, history, self.firing,
                                  self.target, self.path, path_cost, path_evidence, action_evidence, 0, -1)[:3]

    def test_reads_installed_weapon_only_from_owned_inventory(self):
        """A missing reference or wrong owner cannot supply weapon AP or damage."""
        read = self.env["SourceTemplate"]
        self.assertIs(self.weapon, read(self.enemy, self.action, 7))
        self.item.OwnerStateObject.ObjectID = 3
        self.assertIsNone(read(self.enemy, self.action, 7))
        self.item.OwnerStateObject.ObjectID = 2
        self.enemy.InventoryItems.Length = 0
        self.assertIsNone(read(self.enemy, self.action, 7))

    def test_cost_respects_standard_point_type_and_unmodeled_costs(self):
        """Free costs may require AP and special types cannot use standard points."""
        cost = self.env["ReadCost"]
        self.action_cost.bFreeCost = True
        self.action_cost.bAddWeaponTypicalCost = True
        self.weapon.iTypicalActionCost = 1
        self.assertEqual((1, 2), cost(self.action_template, self.weapon, 0, 0))
        self.action_cost.AllowedTypes = UCArray(["special"])
        self.assertEqual((0, 2), cost(self.action_template, self.weapon, 0, 0))
        self.action_template.AbilityCosts.AddItem(self.cost())
        self.assertEqual(-1, cost(self.action_template, None, 0, 0)[0])

    def test_effect_roles_require_actual_metadata(self):
        """Zero damage is distinct from control, support and weapon-based damage."""
        flags = self.env["ReadEffectFlags"]
        self.assertEqual(0, flags(UCArray([self.ranged_damage]), None))
        self.assertEqual(8, flags(UCArray([self.ranged_damage]), self.weapon))
        self.assertEqual(5, flags(UCArray([NS(Flags=1), NS(Flags=4)]), None))

    def test_candidate_requires_known_enemy_and_current_ability_ownership(self):
        """Reject wrong ownership, unknown contacts and replaced state references."""
        authorized = self.env["AuthorizedCandidate"]
        self.assertTrue(authorized(self.own, self.enemy, self.movement, self.action, 7))
        self.action.OwnerStateObject.ObjectID = 99
        self.assertFalse(authorized(self.own, self.enemy, self.movement, self.action, 7))
        self.action.OwnerStateObject.ObjectID = 2
        self.known.Length = 0
        self.assertFalse(authorized(self.own, self.enemy, self.movement, self.action, 7))
        self.known.AddItem(NS(ObjectID=2))
        self.objects[21] = NS()
        self.assertFalse(authorized(self.own, self.enemy, self.movement, self.action, 7))

    def test_move_template_must_be_installed_on_the_same_enemy(self):
        """A renamed movement ability qualifies by reference and properties."""
        check = self.env["IsInstalled"]
        self.move_template.DataName = "RenamedMove"
        self.assertTrue(check(self.enemy, self.movement, 7))
        self.assertEqual((1, 8, 0), self.assess())
        del self.enemy.Abilities[0]
        self.assertFalse(check(self.enemy, self.movement, 7))

    def test_find_probe_actions_uses_installed_shapes_and_existing_contacts(self):
        """Find renamed actions among authorized references without refreshing known enemies."""
        select = self.env["FindProbeActions"]
        refresh = Mock(side_effect=AssertionError("Unexpected contact scan"))
        self.env["Intel"].GetKnownEnemies = refresh
        self.move_template.DataName = "RenamedTraversal"
        self.action_template.DataName = "RenamedWeaponShot"
        self.assertEqual((True, self.movement, self.action),
                         select(self.own, self.enemy, 7, self.known, None, None))
        self.assertEqual((False, None, None),
                         select(self.own, self.enemy, 7, UCArray([NS(ObjectID=99)]), None, None))
        self.assertEqual((False, None, None),
                         select(self.own, self.enemy, 6, self.known, None, None))
        self.action.OwnerStateObject.ObjectID = 99
        self.assertEqual((False, None, None),
                         select(self.own, self.enemy, 7, self.known, None, None))
        refresh.assert_not_called()

    def test_plain_move_shape_rejects_added_effects(self):
        """A movement template that also applies an effect needs a separate model."""
        supports = self.env["SupportsPlainMove"]
        self.assertTrue(supports(self.move_template))
        self.move_template.AbilityShooterEffects.AddItem(NS(Flags=1))
        self.assertFalse(supports(self.move_template))

    def test_assess_exposes_only_the_computed_nominal_remaining_ap(self):
        """Expose a blue or dash price only after the nominal movement calculation."""
        read = self.env["Assess"]
        endpoints = (self.own, self.enemy, self.movement, self.action, 7,
                     self.firing, self.target, self.path)
        self.assertEqual((1, 8, 0, 1), read(*endpoints, 6, 1, 1, 0, -1, self.known))
        self.assertEqual((0, 0, -1, 0), read(*endpoints, 7, 1, 1, 0, -1, self.known))
        self.assertEqual((0, 0, -1, -1), read(*endpoints, 6, 1, 0, 0, -1, self.known))

    def test_blue_dash_and_unsupported_move_prices(self):
        """Use the full native path cost rather than endpoint distance."""
        cost = self.env["ReadMovementCost"]
        self.assertEqual((1, 1), cost(self.enemy, self.movement, 6, 2, 0))
        self.assertEqual((1, 2), cost(self.enemy, self.movement, 6.01, 2, 0))
        self.assertEqual((0, 0), cost(self.enemy, self.movement, 12.01, 2, 0))
        self.movement_cost.bConsumeAllPoints = True
        self.assertEqual((-1, 0), cost(self.enemy, self.movement, 6, 2, 0))

    def test_direct_shot_only_for_the_supported_aim_shape(self):
        """Indirect, reaction, or non-damage actions do not claim a shot angle."""
        shot = self.env["IsDirectShot"]
        self.assertTrue(shot(self.action_template, 8))
        self.assertFalse(shot(self.action_template, 4))
        self.action_template.AbilityToHitCalc.bIndirectFire = True
        self.assertFalse(shot(self.action_template, 8))

    def test_e2e_projected_shot_uses_destination_los_and_directional_cover(self):
        """One blue move and a legal shot yield the cover from the new firing tile."""
        self.assertEqual((1, 8, 0), self.assess())
        self.assertEqual((self.firing, self.target), self.sight.call_args.args[:2])
        self.cover.assert_called_once_with(self.own, self.target, self.firing)
        self.cover.return_value = 2
        self.assertEqual((1, 8, 2), self.assess())
        self.sight.return_value = False
        self.assertEqual((0, 0, -1), self.assess())

    def test_e2e_support_or_item_can_fit_when_the_direct_shot_cannot(self):
        """Check the selected follow-up on its own cost and targeting evidence."""
        self.action_cost.iNumPoints = 2
        self.assertEqual((0, 0, -1), self.assess())
        self.action_template.AbilityTargetEffects = UCArray([NS(Flags=4)])
        self.action_cost.iNumPoints = 1
        self.sight.return_value = False
        self.assertEqual((1, 4, -1), self.assess())
        self.action_template.AbilityCosts.AddItem(NS(Class="X2AbilityCost_Charges"))
        self.action_template.AbilityMultiTargetStyle = NS()
        self.action_template.AbilityToHitCalc = None
        self.action_template.AbilityTargetEffects = UCArray([self.ranged_damage])
        self.assertEqual((1, 10, -1), self.assess())
        self.assertEqual((0, 0, -1), self.assess(action_evidence=0))
        self.assertEqual((-1, 0, -1), self.assess(action_evidence=-1))

    def test_e2e_dash_missing_evidence_and_history_do_not_create_threat(self):
        """A winding route, missing range proof or stale frame stays unqualified."""
        self.assertEqual((0, 0, -1), self.assess(path_cost=7))
        self.assertEqual((-1, 0, -1), self.assess(path_evidence=-1))
        self.assertEqual((-1, 0, -1), self.assess(history=6))
        self.assertEqual((-1, 0, -1), self.assess(action_evidence=-1))
        self.sight.side_effect = self.rewind
        self.assertEqual((-1, 0, -1), self.assess())

    def test_e2e_shooter_damage_alone_does_not_confer_threat(self):
        """An action that only harms its user is not a follow-up against our unit."""
        self.action_template.AbilityTargetEffects.Length = 0
        self.action_template.AbilityShooterEffects.AddItem(self.ranged_damage)
        self.assertEqual((-1, 0, -1), self.assess())

    def rewind(self, *args):
        """Invalidate the frame while a native geometry query is in progress."""
        self.history_index = 6
        return True


if __name__ == "__main__":
    unittest.main()
