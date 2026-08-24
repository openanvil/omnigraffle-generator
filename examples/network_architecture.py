"""
Network architecture diagram example.

Uses the high-level create_network_diagram() function for quick diagrams.
"""
import sys
sys.path.insert(0, "..")

from omnigraffle_generator.graffle_builder import create_network_diagram

builder = create_network_diagram(
    title="HPC Cluster Network",
    layers=["compute", "storage", "management", "fabric"],
    nodes=[
        # Compute nodes
        {"name": "Login-1",  "x": 100, "y": 100, "color": "lightcyan", "text_color": (0,0,0)},
        {"name": "Login-2",  "x": 220, "y": 100, "color": "lightcyan", "text_color": (0,0,0)},
        {"name": "Compute",  "x": 340, "y": 100, "w": 140, "color": "blue"},
        {"name": "GPU Node", "x": 500, "y": 100, "color": "purple"},

        # Storage
        {"name": "Storage Array", "x": 100, "y": 250, "w": 160, "color": "green", "layer": 1},
        {"name": "LNET-1",        "x": 300, "y": 250, "color": "green", "layer": 1},
        {"name": "LNET-2",        "x": 420, "y": 250, "color": "green", "layer": 1},

        # Management
        {"name": "Mgmt Node",    "x": 600, "y": 100, "w": 130, "color": "orange", "text_color": (0,0,0), "layer": 2},
        {"name": "Provisioning", "x": 600, "y": 250, "w": 130, "color": "orange", "text_color": (0,0,0), "layer": 2},

        # Fabric switches
        {"name": "IB Switch 1", "x": 200, "y": 400, "w": 130, "color": "yellow", "text_color": (0,0,0), "layer": 3},
        {"name": "IB Switch 2", "x": 380, "y": 400, "w": 130, "color": "yellow", "text_color": (0,0,0), "layer": 3},
    ],
    connections=[
        {"from_name": "Login-1",  "to_name": "IB Switch 1", "color": "yellow", "width": 2},
        {"from_name": "Login-2",  "to_name": "IB Switch 1", "color": "yellow", "width": 2},
        {"from_name": "Compute",  "to_name": "IB Switch 1", "color": "yellow", "width": 2},
        {"from_name": "GPU Node", "to_name": "IB Switch 2", "color": "yellow", "width": 2},
        {"from_name": "LNET-1",   "to_name": "IB Switch 1", "color": "green",  "width": 2},
        {"from_name": "LNET-2",   "to_name": "IB Switch 2", "color": "green",  "width": 2},
        {"from_name": "Mgmt Node",    "to_name": "Compute",   "arrow": True},
        {"from_name": "Provisioning", "to_name": "Mgmt Node", "arrow": True},
    ],
)

builder.save("network_architecture.graffle")
print("Created: network_architecture.graffle")
