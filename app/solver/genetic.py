"""Genetic Algorithm solver for the Travelling Salesman Problem (TSP)."""

import random

from app.core.routing import tour_length


class GeneticOptimizer:
    def __init__(
        self,
        distance_matrix,
        pop_size=100,
        elite_size=10,
        mutation_rate=0.05,
        generations=50,
        seed=None,
    ):
        self.matrix = distance_matrix
        self.pop_size = pop_size
        self.elite_size = min(elite_size, pop_size)
        self.mutation_rate = mutation_rate
        self.generations = generations
        self.num_cities = len(distance_matrix)
        self.rng = random.Random(seed)   # seed for reproducible experiments

    def route_distance(self, route):
        return tour_length(self.matrix, route)

    def initial_population(self):
        """Random permutations of the stop indices."""
        n = self.num_cities
        return [self.rng.sample(range(n), n) for _ in range(self.pop_size)]

    def rank_routes(self, population):
        """[(index, distance)] sorted shortest first."""
        return sorted(
            ((i, self.route_distance(r)) for i, r in enumerate(population)),
            key=lambda x: x[1],
        )

    def selection(self, pop_ranked):
        """Elitism + binary tournament selection. Returns population indices."""
        distance = dict(pop_ranked)
        chosen = [idx for idx, _ in pop_ranked[:self.elite_size]]
        for _ in range(len(pop_ranked) - self.elite_size):
            a = self.rng.choice(pop_ranked)[0]
            b = self.rng.choice(pop_ranked)[0]
            chosen.append(a if distance[a] < distance[b] else b)
        return chosen

    def crossover(self, parent1, parent2):
        """Ordered Crossover (OX1): keep a slice of parent1, fill from parent2."""
        start, end = sorted(self.rng.randrange(self.num_cities) for _ in range(2))
        middle = parent1[start:end + 1]
        taken = set(middle)
        rest = [c for c in parent2 if c not in taken]
        return rest[:start] + middle + rest[start:]

    def mutate(self, route):
        """Swap mutation: each position swaps with a random one at mutation_rate."""
        for i in range(len(route)):
            if self.rng.random() < self.mutation_rate:
                j = self.rng.randrange(len(route))
                route[i], route[j] = route[j], route[i]
        return route

    def next_generation(self, current_pop):
        pop_ranked = self.rank_routes(current_pop)
        mating_pool = [current_pop[i] for i in self.selection(pop_ranked)]

        # Elites pass through unchanged; the rest are bred and mutated.
        children = [list(r) for r in mating_pool[:self.elite_size]]
        pool = self.rng.sample(mating_pool, len(mating_pool))
        for i in range(len(mating_pool) - self.elite_size):
            child = self.crossover(pool[i], pool[len(mating_pool) - i - 1])
            children.append(self.mutate(child))
        return children

    def solve(self):
        """Return (best_route, best_distance)."""
        pop = self.initial_population()
        for _ in range(self.generations):
            pop = self.next_generation(pop)
        best_idx, best_distance = self.rank_routes(pop)[0]
        return pop[best_idx], best_distance
