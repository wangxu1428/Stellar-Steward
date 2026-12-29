"""Objective-only envelope. Missing events stay unavailable, not free substitutes."""

from .paths61 import GENESIS, NEMESIS
from .rules63 import EvidencePaths, Scenario
from .snapshot63 import enemy_hull


class Events(EvidencePaths):
    systems = 600

    def __init__(self, template):
        super().__init__(template)
        self.resolutions = template.clone()
        self.eligible_kills = template.clone()
        self.regular = template.clone()
        self.agenda = template.clone()
        self.menace = template.clone()

    def record(self, g, delivered, share, home):
        super().record(g, delivered, share, home)
        self.eligible_kills = (g.war * share[:, None, :]).sum(2) * (home > 0)

    def rivals(self, alive, g, kills, captured, tech, science):
        # A system is not a settled planet. Do not credit a conquest without a world event.
        direct = (
            self.eligible_kills
            * enemy_hull(self.systems)
            * (alive & (self.route == NEMESIS))
        )
        enabled = alive & (self.route == GENESIS)
        technology = tech * (100 - 10 * self.empires).clamp_min(10) * enabled
        # Scenario input, annual recurrence, no future observation is consumed.
        law = ((210 - 5 * self.empires) // 20 * 10).clamp_min(50)
        agenda = 5 * law * self.resolutions * enabled
        self.regular += technology
        self.agenda += agenda
        self.menace += direct
        self.points += direct + technology + agenda

    def promote(self, active, tech):
        previous = self.peak.clone()
        super().promote(active, tech)
        # One funded research interval per missing special project / gate technology.
        self.peak = self.peak.minimum(previous + (active & (tech > 0)).long()).where(
            self.route != 3, self.peak
        )


class Bounded(Scenario):
    """Conservative stress scenario for a 600-system map with two active science laws."""

    reserved_slot = 1
    path_class = Events

    def __init__(self, g, *args):
        super().__init__(g, *args)
        g.paths.resolutions.fill_(2)
