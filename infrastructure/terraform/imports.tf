# Adopts your existing live OCI infrastructure (queried from ap-singapore-1)
# into Terraform state without creating duplicate VMs, VCNs, or subnets.
# Private subnet (`private-subnet-1`) and existing inactive `MySQL.Free` (`nextturn`)
# are intentionally left unmanaged here so Terraform never alters/recreates them.

import {
  to = module.network.oci_core_vcn.dojo
  id = "ocid1.vcn.oc1.ap-singapore-1.amaaaaaaslkotzaazi3adywvkdjavbxlfjs673wu4ep7xiuqpc7osblbd4ta"
}

import {
  to = module.network.oci_core_internet_gateway.dojo
  id = "ocid1.internetgateway.oc1.ap-singapore-1.aaaaaaaatpsmogrzrmjeqodbkpvyfsichkp3mxgluzil3mvvu6yg5qi64gla"
}

import {
  to = module.network.oci_core_route_table.public
  id = "ocid1.routetable.oc1.ap-singapore-1.aaaaaaaaufzkcnm6sccxhrcsun4tv4v6czaw5hu5svtw2xh5rsdyylr3yr5a"
}

import {
  to = module.network.oci_core_security_list.public
  id = "ocid1.securitylist.oc1.ap-singapore-1.aaaaaaaar7s233gdl5yrrjb76sndsprux4krbspqrsgkg2tcv6k3ula7rt4q"
}

import {
  to = module.network.oci_core_subnet.public
  id = "ocid1.subnet.oc1.ap-singapore-1.aaaaaaaars4s4bustcbi4rrtuagh7x2us5l6kltr2fr2hquuypbonzct4qua"
}

import {
  to = module.compute.oci_core_instance.designdojo
  id = "ocid1.instance.oc1.ap-singapore-1.anzwsljrslkotzac3freypfvyud6cf74kw346d5eigokgd2jxo5insdpvvwa"
}
