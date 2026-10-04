/**
 * groupGraph.ts
 *
 * Nordic enterprise corporate group hierarchy (Koncernstruktur) modeling,
 * cycle-safe directed acyclic graph (DAG) traversals, and cross-entity
 * stakeholder mapping.
 *
 * Pure TypeScript, zero external dependencies.
 */

import type { CorporateGroupNode, NordicCountryCode } from "./types/continuous";

export interface GroupHierarchyTree {
  readonly root: CorporateGroupNode;
  readonly subsidiaries: readonly CorporateGroupNode[];
  readonly totalGroupHeadcount: number;
  readonly totalGroupTurnoverEur: number;
  readonly hasCycle: boolean;
}

/**
 * Cycle detection algorithm using iterative DFS with three-color state tracking
 * (0 = unvisited, 1 = visiting/in-stack, 2 = visited/done).
 * Eliminates recursion to guarantee safety against call stack overflows on arbitrarily large graphs.
 */
export function hasGraphCycle(
  nodes: readonly { orgNr: string; parentOrgNr: string | null }[] | Map<string, readonly string[]>
): boolean {
  const adj = new Map<string, string[]>();

  if (nodes instanceof Map) {
    for (const [k, v] of nodes) {
      adj.set(k, [...v]);
    }
  } else {
    for (const node of nodes) {
      if (!adj.has(node.orgNr)) adj.set(node.orgNr, []);
      if (node.parentOrgNr) {
        if (!adj.has(node.parentOrgNr)) adj.set(node.parentOrgNr, []);
        adj.get(node.parentOrgNr)!.push(node.orgNr);
      }
    }
  }

  // 1 = visiting (in active DFS branch), 2 = visited (fully explored)
  const state = new Map<string, 1 | 2>();

  for (const startNode of adj.keys()) {
    if (state.has(startNode)) continue;

    const stack: { node: string; neighborIndex: number }[] = [
      { node: startNode, neighborIndex: 0 },
    ];
    state.set(startNode, 1);

    while (stack.length > 0) {
      const top = stack[stack.length - 1];
      const neighbors = adj.get(top.node) || [];

      if (top.neighborIndex < neighbors.length) {
        const next = neighbors[top.neighborIndex];
        top.neighborIndex++;

        const nextState = state.get(next);
        if (nextState === 1) {
          // Back-edge detected pointing to an ancestor currently in the call stack
          return true;
        } else if (nextState === undefined) {
          // Forward tree edge: descend
          state.set(next, 1);
          stack.push({ node: next, neighborIndex: 0 });
        }
      } else {
        // All branches explored without cycles: mark node complete and backtrack
        state.set(top.node, 2);
        stack.pop();
      }
    }
  }

  return false;
}

/**
 * Builds a deterministic mock group hierarchy for a Swedish/Nordic operating entity.
 */
export function buildMockCorporateGroup(
  operatingOrgNr: string,
  operatingCompanyName: string,
  country: NordicCountryCode = "SE"
): GroupHierarchyTree {
  const isHoldingSelf = /(?:^|[\s-])(group|holding|koncern)(?:$|[\s.,-])/i.test(operatingCompanyName);

  const parentOrgNr = isHoldingSelf ? operatingOrgNr : `556000-${operatingOrgNr.slice(-4)}`;
  const parentName = isHoldingSelf ? operatingCompanyName : `${operatingCompanyName.replace(/ AB| Oy| ApS| AS/g, "")} Group AB`;

  const parentNode: CorporateGroupNode = {
    orgNr: parentOrgNr,
    name: parentName,
    country,
    role: "Moderbolag",
    parentOrgNr: null,
    ownershipPercent: null,
    annualTurnoverEur: 145_000_000,
    employeeCount: 480,
    isCsrdSubject: true,
  };

  const operatingNode: CorporateGroupNode = {
    orgNr: operatingOrgNr,
    name: operatingCompanyName,
    country,
    role: isHoldingSelf ? "Moderbolag" : "Dotterbolag",
    parentOrgNr: isHoldingSelf ? null : parentOrgNr,
    ownershipPercent: isHoldingSelf ? null : 100,
    annualTurnoverEur: 42_000_000,
    employeeCount: 165,
    isCsrdSubject: false,
  };

  const siblingNode: CorporateGroupNode = {
    orgNr: `556789-${operatingOrgNr.slice(-4)}`,
    name: `${operatingCompanyName.replace(/ AB| Oy| ApS| AS/g, "")} Digital Solutions OY`,
    country: "FI",
    role: "Dotterbolag",
    parentOrgNr: parentOrgNr,
    ownershipPercent: 100,
    annualTurnoverEur: 18_000_000,
    employeeCount: 75,
    isCsrdSubject: false,
  };

  const nodes = isHoldingSelf ? [parentNode, siblingNode] : [parentNode, operatingNode, siblingNode];
  const cycleDetected = hasGraphCycle(nodes);

  const subsidiaries = nodes.filter((n) => n.orgNr !== parentNode.orgNr);
  const totalHeadcount = nodes.reduce((sum, n) => sum + n.employeeCount, 0);
  const totalTurnover = nodes.reduce((sum, n) => sum + n.annualTurnoverEur, 0);

  return {
    root: parentNode,
    subsidiaries,
    totalGroupHeadcount: totalHeadcount,
    totalGroupTurnoverEur: totalTurnover,
    hasCycle: cycleDetected,
  };
}

/**
 * Synthesizes cross-entity buyer alignment rules.
 * Directs the sales representative to engage the holding parent for consolidated IT
 * budget approval while pitching the technical evaluation directly to the operating unit.
 */
export function getCrossEntityEngagementPlaybook(tree: GroupHierarchyTree): {
  readonly economicBuyerLocation: string;
  readonly technicalBuyerLocation: string;
  readonly executiveTalkingPoint: string;
  readonly procurementWedge: string;
} {
  return {
    economicBuyerLocation: `Group Executive Level (${tree.root.name} - ${tree.root.country})`,
    technicalBuyerLocation: "Operating Subsidiary Engineering Team",
    executiveTalkingPoint: `Illustration only: placeholder group turnover implies about €${Math.round((tree.totalGroupTurnoverEur * 0.008) / 1000)}k. That figure is not from a filing.`,
    procurementWedge: `The operating plant adopts Prometheus remote_write without centralized procurement friction; group consolidation triggers subsequent license savings.`,
  };
}
