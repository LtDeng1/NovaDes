from build123d import Box, Cylinder

plate = Box(30, 20, 6)
hole = Cylinder(3, 8)
part = plate - hole
show_object(part, name="plate")