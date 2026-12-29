"""Test the shared approach segment with the same map, group and reaction adapters as direct LOS."""
import re
from types import SimpleNamespace as NS
import unittest

from test_environment_choice_v103 import Vector
from test_melee_additional_contact import CONTACT, ContactFixture, Tile, UnitFixture
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


class SharedApproach(unittest.TestCase):
    """Two active squad members, an inactive enemy group and a legal blue step."""

    def setUp(self):
        """Use consistent SDK distances and current actor identities throughout one frame."""
        self.start, self.end = Tile(21, 17, 1), Tile(27, 19, 1)
        self.s = UnitFixture(1, "Grenadier")
        self.friend = UnitFixture(2, "Specialist")
        self.friend.TileLocation = Tile(19, 24, 1)
        self.friend.IsConcealed = lambda: False
        self.friend.UnitSize = 1
        self.fx = ContactFixture(self.s, UnitFixture(10, "Target", 9, "Alien"), [self.start, self.end])
        self.fx.target.UnitSize = 1
        self.fx.target.TileLocation = Tile(49, 25, 1)
        self.fx.target.GetCurrentStat = lambda _: 12
        self.fx.detector.TileLocation = Tile(48, 25, 1)
        self.fx.detector.GetCurrentStat = lambda _: 12
        self.fx.history.roster = [self.s, self.friend]
        self.s.GetAssociatedPlayerID = lambda: 5
        self.friend.FindAbility = lambda _: NS(ObjectID=54)
        self.s.GetVisibilityRadius = self.friend.GetVisibilityRadius = lambda: 27
        self.partner_shot = self.fx.objects[54] = self.make_shot(2)
        self.shot = self.make_shot(1)
        self.seen = {}
        self.world = NS(IsTileOutOfRange=lambda _: False,
            GetPositionFromTileCoordinates=lambda t: Vector(t.X, t.Y, t.Z) * 96,
            GetTileCoordinatesFromPosition=lambda p: Tile(round(p.X / 96), round(p.Y / 96), round(p.Z / 96)),
            CanSeeTileToTile=self.ray)
        self.ready = True
        self.offered = False
        self.uc = self.bind()

    @staticmethod
    def make_shot(owner):
        """One installed rifle reaction with a sight-limited native range."""
        return NS(OwnerStateObject=NS(ObjectID=owner), GetValidWeaponRange=lambda: (0, 0),
                  GetMyTemplate=lambda: NS(AbilityTargetStyle=NS(Class="single")))

    def ray(self, source, target):
        """Track the sample shared across all three rays and simulate native distance."""
        self.seen.setdefault(source, []).append(target)
        pos = self.world.GetPositionFromTileCoordinates
        return True, NS(DefaultTargetDist=(pos(source) - pos(target)).norm2())

    def bind(self):
        """Adapt out values, iterator syntax and SDK classes while retaining every policy gate."""
        squad = NS(IsLocalSoldier=lambda actor, owner: owner == 5,
                   HasReadyOpeningOverwatch=lambda actor: self.ready, HasAffordableOpeningReaction=lambda *_: True,
                   FindOverwatch=lambda *_: (self.offered, NS(AbilityObjectRef=NS(ObjectID=54))),
                   HasAmbushShotAmmo=lambda *args: True)
        env = dict(vars(self.fx.uc), Squad=squad, XWORLD=self.world, eStat_Mobility=1,
                   Combat=NS(ResolveStockReactionShot=lambda _, shot: shot,
                             IsReclaimableControlledSquadmate=lambda *_: False),
                   XComGameState_Ability=lambda a: a, FMin=min, Normal=lambda v: v * (1/v.norm2()**0.5),
                   METERSTOUNITS=lambda meters: meters * 64)
        source = CONTACT.read_text()
        for name, args in (
            ("LanePartner", "Soldier,Partner=None"),
            ("PartnerReaction", "Partner"), ("SharedSight", "Soldier,Shot"),
            ("SharedRay", "Position,Sample,Sight"),
            ("SharedSegment", "Origin,Destination,Support,EnemyTile,Advance,Sight,PartnerSight,RemainingLOS,Detail=''"),
            ("CompareSharedApproach", "Soldier,Shot,Destination,HistoryIndex,KnownUnits,RemainingDetectors,RemainingLOS,Evidence=''"),
        ):
            body = function_body(source, name)
            for original, replacement in (
                ("class'APX_SquadPlanner'.static.", "Squad."), ("class'APX_CombatPlanner'.static.", "Combat."),
                ("class'APX_FullIntel'.default.", "FullIntel."), ("class'X2AbilityTarget_Single'", '"single"'),
                ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)", "foreach XCOMHISTORY.roster(Member)"),
                ("if (!Squad.FindOverwatch(Partner, Arm, Slot, PointCost))", "Ok, Arm = Squad.FindOverwatch(Partner); if (!Ok)"),
                ("Shot.GetValidWeaponRange(MinRange, MaxRange);", "MinRange, MaxRange = Shot.GetValidWeaponRange();"),
                ("return `XWORLD.CanSeeTileToTile(Position, Sample, Visibility)",
                 "Seen, Visibility = XWORLD.CanSeeTileToTile(Position, Sample); return Seen"),
                ("for (Index = 0; Index < 4; ++Index)", "for Index in range(4)"),
                ("Choice = SharedSegment(", "Choice, RemainingLOS, Detail = SharedSegment("),
                ("Evidence $=", "Evidence = Evidence $")):
                body = body.replace(original, replacement)
            if name == "SharedSegment":
                body = "SharedNow=0; SharedAfter=0; AloneNow=0; AloneAfter=0;" + body
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS, Detail);", body)
            if name == "CompareSharedApproach":
                body = "Preference=0;" + body
                body = re.sub(r"Evidence = Evidence (.*?);", r"CurrentContactEvidence = Evidence \1; Evidence = CurrentContactEvidence;", body)
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS, Evidence);", body)
            env[name] = compile_fragment(name, args, body, env)
        return NS(**env)

    def compare(self, rays=24):
        """Evaluate both current and projected friendly lines on the same enemy segment."""
        return self.uc.CompareSharedApproach(self.s, self.shot, self.end, 37, self.fx.known, 4, rays)

    def test_isolated_advance_then_overlapping_alternative(self):
        """Holding is preferable in isolation. A closer supporter makes the same advance useful."""
        result, remaining, detail = self.compare()
        self.assertEqual((-1, 0), (result, remaining))
        self.assertIn("alone_after=", detail)
        self.assertEqual(self.seen[self.start], self.seen[self.end])
        self.assertEqual(self.seen[self.start], self.seen[self.friend.TileLocation])
        self.friend.TileLocation = Tile(28, 22, 1)
        self.fx.known.pop(0)
        self.assertEqual(1, self.compare()[0])
        self.assertEqual((0, 11, ""), self.compare(11))

    def test_reaction_and_partner_identity(self):
        """Missing or ambiguous support cannot qualify, including an unaffordable reaction."""
        self.assertIs(self.uc.LanePartner(self.s), self.friend)
        self.assertIs(self.uc.PartnerReaction(self.friend), self.partner_shot)
        self.ready = False
        self.assertIsNone(self.uc.PartnerReaction(self.friend))
        self.assertIn("unavailable_reaction", self.compare()[2])
        self.offered = True
        self.assertIs(self.uc.PartnerReaction(self.friend), self.partner_shot)
        self.assertEqual(0, self.uc.SharedSight(self.s, self.partner_shot))
        self.assertEqual(1728, self.uc.SharedSight(self.s, self.shot))
        self.fx.history.roster.append(self.friend)
        self.assertIsNone(self.uc.LanePartner(self.s))

    def test_boundary_and_unknown_segment(self):
        """The range boundary is inclusive. A short ray budget never certifies coverage."""
        self.assertTrue(self.uc.SharedRay(self.start, Tile(39, 17, 1), 1728))
        self.assertFalse(self.uc.SharedRay(self.start, Tile(40, 17, 1), 1728))
        self.assertEqual((0, 11, ""), self.uc.SharedSegment(
            self.start, self.end, self.friend.TileLocation, self.fx.detector.TileLocation, 768, 1728, 1728, 11))
