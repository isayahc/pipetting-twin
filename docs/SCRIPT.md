# Pipetting Twin Topology

We built a digital twin application to connect an intelligence layer for scientific reasoning with physical-style lab infrastructure.

For this demo, the physical system is a pipetting machine digital twin with a browser UI, a FastAPI backend, simulated instruments, and multiple AG2 agents.

## Agent Graph

```mermaid
flowchart TD
    User[User]
    UI[Browser UI / WASM Pipetting Twin]
    Backend[FastAPI Backend]
    Runs[Run Records + Telemetry]
    WS[WebSocket Event Stream]

    subgraph FeedbackLoop["Closed-Loop Experiment Flow"]
        LabUIAgent[lab-ui-agent]
        FeedbackAgent[lab-feedback-agent]
        PrepTool[prepare_enzyme_assay / prepare_plate]
        ReadTool[read_enzyme_plate / read_plate]
        HistoryTool[get_visual_plate_state / get_experiment_history]
        LiquidHandler[LiquidHandler Simulator]
        PlateReader[PlateReader Simulator]
    end

    subgraph ProtocolPipeline["Protocol Planning Flow"]
        Coordinator[coordinator]
        ProtocolAgent[protocol-agent]
        PredictionAgent[prediction-agent]
        RobotProtocol[Typed Robot Transfer Protocol]
        Predictions[Predicted Per-Well Outcomes]
    end

    subgraph ResearchFlow["Evidence-Backed Protocol Generation"]
        ResearchedAgent[researched-protocol-agent]
        SearchTool[search_protocol_sources]
        Tavily[Tavily Search API]
        ProtocolSources[Approved Protocol Sources]
        ScientificProtocol[Scientific Protocol]
        Deck[12-Well Deck Configuration]
    end

    User --> UI
    UI -->|POST /run-agent| Backend
    UI -->|POST /run-protocol| Backend
    UI -->|POST /run-researched-protocol| Backend
    UI <-->|live events| WS
    WS --> UI
    Backend --> WS
    Backend --> Runs

    Backend -->|feedback demo run| LabUIAgent
    FeedbackAgent --> PrepTool
    FeedbackAgent --> ReadTool
    FeedbackAgent --> HistoryTool
    LabUIAgent --> PrepTool
    LabUIAgent --> ReadTool
    LabUIAgent --> HistoryTool
    PrepTool --> LiquidHandler
    ReadTool --> PlateReader
    LiquidHandler --> PlateReader
    PrepTool --> Backend
    ReadTool --> Backend
    HistoryTool --> Backend
    Backend -->|animate transfers + reads| WS

    Backend -->|run protocol request| Coordinator
    Coordinator --> ProtocolAgent
    Coordinator --> PredictionAgent
    ProtocolAgent --> RobotProtocol
    PredictionAgent --> Predictions
    RobotProtocol --> Backend
    Predictions --> Backend
    Backend -->|protocol_done + predictions + transfer events| WS

    Backend -->|run researched protocol request| ResearchedAgent
    ResearchedAgent --> SearchTool
    SearchTool --> Tavily
    Tavily --> ProtocolSources
    ProtocolSources --> Tavily
    Tavily --> SearchTool
    SearchTool --> ResearchedAgent
    ResearchedAgent --> ScientificProtocol
    ResearchedAgent --> Deck
    ResearchedAgent --> RobotProtocol
    ResearchedAgent --> Predictions
    ScientificProtocol --> Backend
    Deck --> Backend
    RobotProtocol --> Backend
    Predictions --> Backend
    Backend -->|plate_config + research_evidence + replayable events| WS
```

## Flow Summary

1. The user interacts with the browser-based pipetting twin.
2. The UI sends run requests to the FastAPI backend and receives animation events over WebSocket.
3. The backend chooses one of three agent paths:
   `lab-ui-agent` for a direct visual feedback demo,
   `coordinator -> protocol-agent + prediction-agent` for protocol planning,
   or `researched-protocol-agent` for evidence-backed protocol generation.
4. Agent outputs are translated into deck state, predicted outcomes, and transfer events.
5. The backend records runs and telemetry, then streams those events back to the UI for live animation and replay.
