"""Knowledge Graph builder transforming MongoDB memories into React Flow nodes & edges."""

from __future__ import annotations

from typing import Dict, List

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.memory import (
    GraphEdge,
    GraphNode,
    KnowledgeGraphResponse,
    MemoryRecord,
    MemoryStatus,
    StatementType,
)

RELATIONSHIP_LABELS = {
    "works_at": "Works at",
    "lives_in": "Lives in",
    "studied_at": "Studied at",
    "uses": "Uses",
    "likes": "Likes",
    "located_in": "Located in",
    "has_role": "Has role",
    "related_to": "Related to",
}


class GraphService:
    """Constructs interactive entity + fact + lineage graphs from stored memories."""

    async def build_graph(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str = "default",
    ) -> KnowledgeGraphResponse:
        cursor = db.memories.find(
            {"workspace_id": workspace_id, "status": {"$ne": MemoryStatus.REJECTED.value}},
            {"_id": 0},
        ).sort("recorded_at", 1)
        docs = await cursor.to_list(length=500)
        memories = [MemoryRecord.model_validate(d) for d in docs]

        nodes: Dict[str, GraphNode] = {}
        edges: List[GraphEdge] = []

        for mem in memories:
            # 1. Source Entity Node (e.g. User, Server A)
            src_node_id = f"entity::{mem.entity.strip().lower()}"
            if src_node_id not in nodes:
                nodes[src_node_id] = GraphNode(
                    id=src_node_id,
                    label=mem.entity,
                    node_kind="entity",
                    entity_type=mem.entity_type,
                    metadata={"entity": mem.entity, "entity_type": mem.entity_type},
                )

            # 2. Fact Node (carries status: active / historical / disputed / inferred)
            effective_status = (
                "inferred"
                if mem.statement_type == StatementType.INFERRED and mem.status == MemoryStatus.ACTIVE
                else mem.status.value
            )
            fact_node_id = f"fact::{mem.memory_id}"
            nodes[fact_node_id] = GraphNode(
                id=fact_node_id,
                label=f"{mem.attribute.replace('_', ' ')}: {mem.value}",
                node_kind="fact",
                entity_type="MemoryFact",
                status=effective_status,
                statement_type=mem.statement_type.value,
                memory=mem,
                metadata={
                    "memory_id": mem.memory_id,
                    "context": mem.context,
                    "confidence": mem.confidence,
                    "valid_from": mem.valid_from,
                    "valid_to": mem.valid_to,
                },
            )

            # 3. Target Value Entity Node (e.g. Google, Microsoft, Ranchi, Python)
            tgt_node_id = f"target::{mem.target_type.lower()}::{mem.value.strip().lower()}"
            if tgt_node_id not in nodes:
                nodes[tgt_node_id] = GraphNode(
                    id=tgt_node_id,
                    label=mem.value,
                    node_kind="entity",
                    entity_type=mem.target_type,
                    metadata={"entity": mem.value, "entity_type": mem.target_type},
                )

            rel_label = RELATIONSHIP_LABELS.get(
                mem.relationship, mem.relationship.replace("_", " ").capitalize()
            )
            edges.append(
                GraphEdge(
                    id=f"edge::{src_node_id}->{fact_node_id}",
                    source=src_node_id,
                    target=fact_node_id,
                    label=rel_label,
                    edge_kind="relationship",
                    status=effective_status,
                )
            )
            edges.append(
                GraphEdge(
                    id=f"edge::{fact_node_id}->{tgt_node_id}",
                    source=fact_node_id,
                    target=tgt_node_id,
                    label="Value",
                    edge_kind="related_to",
                    status=effective_status,
                )
            )

            # Temporal supersession edge ("Replaced by")
            if mem.superseded_by:
                edges.append(
                    GraphEdge(
                        id=f"edge::replaced::{mem.memory_id}->{mem.superseded_by}",
                        source=f"fact::{mem.memory_id}",
                        target=f"fact::{mem.superseded_by}",
                        label="Replaced by",
                        edge_kind="replaced_by",
                        status="historical",
                    )
                )

        return KnowledgeGraphResponse(
            workspace_id=workspace_id,
            nodes=list(nodes.values()),
            edges=edges,
            is_demo=(workspace_id == "demo"),
        )


graph_service = GraphService()
