"""One real launch, an active controller and a death-linked secondary target."""
from types import SimpleNamespace as NS
import unittest

from test_grenade_evidence_v141 import Encounter, SOURCE
from test_live_unit_stats import UCArray, UnitFixture
from test_routine_contact_budget_v55 import compile_fragment, CLASSES
from test_ui_gating import function_body


def ref(key):
    """Native state reference."""
    return NS(ObjectID=key)


class AreaLinks(unittest.TestCase):
    """Execute the actual link reader, lethal floor, blast ranking and recorder."""

    def setUp(self):
        """Install two different effects from the same source and a duplicated visible reference."""
        case = self.case = Encounter()
        self.fx = fx = case.area
        self.source = fx.fx.enemy
        self.source.stats["eStat_HP"] = 2
        self.source.FindAbility = lambda _: ref(56)
        case.actor.ControllingPlayer = ref(5)
        self.objects = objects = dict(fx.fx.objects)
        for key, name in [(18, "Control"), (19, "Link")]:
            actor = objects[key] = UnitFixture(key, name, 9, "Alien")
            actor.IsMindControlled = lambda n=name: n == "Control"
            actor.AffectedByEffects.append(ref(100 + key))
            objects[100 + key] = NS(bRemoved=False, ApplyEffectParameters=NS(
                SourceStateObjectRef=ref(10), TargetStateObjectRef=ref(key)),
                GetX2Effect=lambda n=name: NS(EffectName=n, bRemoveWhenSourceDies=True))
        env = dict(XCOMHISTORY=NS(GetGameStateForObjectID=objects.get), INDEX_NONE=-1,
                   XComGameState_Unit=lambda x: x, XComGameState_Effect=lambda x: x,
                   X2Effect_MindControl=lambda x: x if x.EffectName == "Control" else None,
                   WasControlledByPlayerBeforeEffect=lambda *_: True, Min=min,
                   Enemies=UCArray(map(ref, [10, 11, 18, 19, 19])), IsVisibleHostile=lambda *_: True)
        body = function_body((CLASSES / "APX_CombatPlanner.uc").read_text(), "GetKnownSourceBenefits")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, VisibleEnemies);",
                            "VisibleEnemies = Enemies;")
        body = body.replace("class'X2Ability_Sectoid'.default.SireZombieLinkName", '"Link"')
        body = body.replace("for (Index = 0; Index < Min(64, VisibleEnemies.Length); ++Index)",
                            "for Index in range(Min(64, VisibleEnemies.Length))")
        for code in ("a", "z"):
            body = body.replace(f'LinkIDs $= "{code}" $ LinkedUnit.ObjectID $ ",";',
                                f'LinkIDs += "{code}" + str(LinkedUnit.ObjectID) + ",";')
        body += "return (ReleasedAllies, LinkedEnemies, LinkIDs);"
        self.links = compile_fragment("Links", "SourceUnit,Enemy,DirectTargets", body, env)
        fx.env["Combat"].GetKnownSourceBenefits = self.links
        body = function_body(SOURCE, "CountAreaLinks").replace(
            "class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Soldier, Enemy, Friends, Zombies);",
            "Friends, Zombies, IDs = Read(Soldier,Enemy,UCArray());")
        self.count = compile_fragment("Count", "Soldier,Target,Released=0,Linked=0",
            body + "return (Released,Linked);", dict(env, Read=self.links))
        case.gear.env["CountAreaLinks"] = self.count
        case.observe()

    def test_release_and_record(self):
        """The point wins by 70 only if its two relationships are both live."""
        self.fx.fx.other.FindAbility = lambda _: ref(0)
        plan, records = self.case.scan()
        best = records[-1]
        self.assertIn("10-a18,z19,", best["best_links"])
        self.assertEqual(best["best_impact"], "300,0,0")
        self.assertIn("10,", best["best_targets"])
        self.assertEqual(self.count(self.case.actor, plan[1].AvailableTargets[0]), (1, 1))
        self.objects[118].bRemoved = True
        self.objects[119].ApplyEffectParameters.SourceStateObjectRef = ref(99)
        ordinary, _ = self.case.scan()
        self.assertAlmostEqual(plan[5] - ordinary[5], 70)
        self.assertTrue(self.fx.prepare(ordinary))

    def test_threshold_and_overlap(self):
        """A nonlethal preview or an independently hit zombie cannot earn the same bonus."""
        args = self.case.actor, self.source, UCArray([ref(10),ref(19)])
        self.assertEqual(self.links(*args)[:2], (1,0))
        value = self.fx.env["BlastLinkValue"]
        self.assertEqual(value(*args, 3, 3, ""), 45)
        for floor, health in [(3,4), (0,1), (2,0)]:
            self.assertEqual(value(*args, floor, health, ""), 0)
        self.source.IsImmuneToDamage = lambda _: True
        self.assertEqual(value(*args, 3, 3, ""), 0)
