#pragma once

#include <AMReX_Geometry.H>
#include <AMReX_MultiFab.H>

static_assert(AMREX_SPACEDIM == 3, "the demo assumes a 3D AMReX build");

namespace heat {

// phi = Gaussian bump in the middle of the unit cube.
void initialize(amrex::MultiFab& phi, const amrex::Geometry& geom);

// One forward-Euler step of d(phi)/dt = laplacian(phi), periodic boundaries.
// Ghost cells are exchanged between MPI ranks with FillBoundary.
void advance(amrex::MultiFab& phi, const amrex::Geometry& geom, amrex::Real dt);

// Largest stable explicit time step (with a safety factor).
amrex::Real stable_dt(const amrex::Geometry& geom);

// A periodic n^3 grid on the unit cube, split into boxes of at most max_box^3.
struct Grid {
    amrex::Geometry geom;
    amrex::BoxArray ba;
    amrex::DistributionMapping dm;
};
Grid make_grid(int n, int max_box);

}  // namespace heat
