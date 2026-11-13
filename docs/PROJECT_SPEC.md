# CrowdSentinel AI — Project Specification

## 1. Project Overview

CrowdSentinel AI is an AI-powered video intelligence and crowd-safety analysis platform.

It analyses uploaded crowded-place and event videos using pretrained computer-vision models and combines the results with geographical venue information and interactive pathway simulations.

This is a research and demonstration prototype, not a live emergency-management system.

## 2. Technology Stack

Frontend:
- React
- TypeScript
- Vite
- Tailwind CSS
- React Router
- Leaflet
- Chart.js

Backend:
- Python 3.11
- FastAPI

Database and authentication:
- Supabase
- PostgreSQL
- Supabase Auth
- Row Level Security

Computer vision:
- YOLO pretrained person detection
- ByteTrack anonymous temporary tracking
- OpenCV movement analysis
- Optional CSRNet-style crowd-density estimation

AI video processing will initially use remote infrastructure because the development laptop has 8 GB RAM and no dedicated GPU.

## 3. User Interfaces

### Volunteer Dashboard
- Overall venue overview
- Crowd-density indicators
- Pathway availability
- Crowd-risk indicators
- Incident reporting
- AI Help Centre

### Venue Committee Dashboard
- Video Analysis Studio
- Crowd counting
- Crowd-density analysis
- Movement analysis
- Crowd-risk intelligence
- Interactive venue map
- Pathway Simulation Lab
- Volunteer deployment and check-in overview
- Incident management
- AI Help Centre

### Public Help Centre
- Accessible without login
- Officially sourced crowd-safety information
- Retrieval-based answers
- Source references
- No unverified emergency directions

## 4. Video Analysis Studio

Users should be able to:
1. Upload an authorised demonstration video.
2. Select an analysis mode.
3. Submit the video for processing.
4. View processing status.
5. View annotated video results where supported.
6. View crowd-counting and density results.
7. View aggregate movement indicators.
8. View timestamps, confidence and model limitations.

## 5. AI Modules

- CrowdCount Engine: estimates people counts.
- DensitySense Engine: estimates crowd density.
- FlowTrack Engine: analyses temporary anonymous movement tracks.
- FlowAnalysis Engine: analyses aggregate movement patterns.
- RiskIntelligence Engine: generates explainable safety indicators.

Do not claim guaranteed stampede prediction.

## 6. Venue Map Intelligence

- Display a geographical map of West Bengal.
- Add selected city and venue markers.
- Display venue information when a marker is selected.
- Display surrounding geographical road context where appropriate.
- Open a dedicated venue demonstration layout.

Only show verified real-world access information.

## 7. Pathway Simulation Lab

- Use a fictional or purpose-built venue layout.
- Display illustrative pathways and zones.
- Allow committee users to change pathway status.
- Show before-and-after comparisons.
- Update simulated indicators.
- Clearly distinguish simulation from actual measurements.

Do not generate autonomous evacuation instructions.

## 8. Privacy and Safety

- No face recognition.
- No biometric identification.
- No persistent identity tracking.
- Use temporary anonymous tracking only when necessary.
- Use authorised or suitable research video datasets.
- Label simulated and sample data clearly.
- Keep humans responsible for reviewing safety indicators.

## 9. Development Strategy

Build in the following order:

1. Project foundation.
2. Authentication and database.
3. Volunteer dashboard.
4. Committee dashboard.
5. Video Analysis Studio.
6. Computer-vision integration.
7. Risk intelligence.
8. Geographical venue map.
9. Pathway simulation.
10. Public Help Centre.
11. Testing and deployment.