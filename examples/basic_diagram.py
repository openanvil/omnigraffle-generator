"""
Basic OmniGraffle diagram example.

Creates a simple 4-node diagram with connections and labels.
"""
import sys
sys.path.insert(0, "..")

from omnigraffle_generator.graffle_builder import GraffleBuilder

b = GraffleBuilder(title="Basic Example", creator="OpenAnvil")

# Add shapes
server1 = b.add_shape(100, 100, 120, 40, text="Server 1",
                      fill_color="blue", name="Server 1")
server2 = b.add_shape(100, 200, 120, 40, text="Server 2",
                      fill_color="blue", name="Server 2")
switch = b.add_shape(350, 150, 120, 40, text="Core Switch",
                     fill_color="green", name="Switch")
firewall = b.add_shape(600, 150, 120, 40, text="Firewall",
                       fill_color="red", name="Firewall")

# Connect them
b.add_line(from_id=server1, to_id=switch, color="blue", width=2.0)
b.add_line(from_id=server2, to_id=switch, color="blue", width=2.0)
b.add_line(from_id=switch, to_id=firewall, color="red", width=2.0,
           head_arrow="FilledArrow")

# Add a title label
b.add_text_label(100, 50, "Data Center — Rack 1",
                 font_size=16, text_color=(0, 0, 0), bold=True)

b.save("basic_diagram.graffle")
print("Created: basic_diagram.graffle")
