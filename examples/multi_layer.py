"""
Multi-layer diagram example.

Demonstrates creating diagrams with multiple named layers,
grouped shapes, and rotated labels.
"""
import sys
sys.path.insert(0, "..")

from omnigraffle_generator.graffle_builder import GraffleBuilder

b = GraffleBuilder(title="Multi-Layer Demo", creator="OpenAnvil")

# Set up layers
b._layers = []
l_infra   = b.add_layer("Infrastructure")
l_network = b.add_layer("Network")
l_labels  = b.add_layer("Labels")

# Infrastructure layer — server rack
rack = b.add_shape(100, 100, 200, 300, text="", fill_color="lightgray",
                   layer=l_infra, stroke=True, stroke_color="darkgray",
                   stroke_width=2, name="Rack-1")

for i in range(6):
    b.add_shape(110, 115 + i * 45, 180, 35,
                text=f"Server-{i+1}", fill_color="darkblue",
                font_size=9, layer=l_infra)

# Network layer — switches and connections
sw1 = b.add_shape(400, 150, 140, 35, text="ToR Switch A",
                  fill_color="green", layer=l_network, name="ToR-A")
sw2 = b.add_shape(400, 250, 140, 35, text="ToR Switch B",
                  fill_color="green", layer=l_network, name="ToR-B")
core = b.add_shape(600, 200, 140, 35, text="Core Router",
                   fill_color="orange", text_color=(0,0,0),
                   layer=l_network, name="Core")

b.add_line(from_id=sw1, to_id=core, color="green", width=2,
           layer=l_network, head_arrow="FilledArrow")
b.add_line(from_id=sw2, to_id=core, color="green", width=2,
           layer=l_network, head_arrow="FilledArrow")

# Uplink lines from rack area to switches
b.add_line(from_point=(310, 180), to_id=sw1, color="blue",
           width=1.5, layer=l_network)
b.add_line(from_point=(310, 280), to_id=sw2, color="blue",
           width=1.5, layer=l_network)

# Labels layer
b.add_text_label(100, 70, "Cabinet A-01", font_size=14,
                 text_color=(0, 0, 0), layer=l_labels, bold=True)
b.add_text_label(400, 120, "Network Fabric", font_size=12,
                 text_color=(80, 80, 80), layer=l_labels)

# Rotated vertical label
b.add_shape(70, 150, 20, 200, text="RACK", fill_color=None,
            text_color=(150, 150, 150), font_size=12,
            layer=l_labels, rotation=90, magnets=False)

b.save("multi_layer.graffle")
print("Created: multi_layer.graffle")
