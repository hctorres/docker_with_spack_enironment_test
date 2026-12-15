#include "heat.H"

#include <AMReX_MFIter.H>

#include <cmath>

namespace heat {

Grid make_grid(int n, int max_box) {
    amrex::Box domain(amrex::IntVect(0), amrex::IntVect(n - 1));
    amrex::RealBox real_box({0.0, 0.0, 0.0}, {1.0, 1.0, 1.0});
    amrex::Array<int, AMREX_SPACEDIM> periodic{1, 1, 1};
    Grid g;
    g.geom.define(domain, real_box, amrex::CoordSys::cartesian, periodic);
    g.ba.define(domain);
    g.ba.maxSize(max_box);
    g.dm.define(g.ba);
    return g;
}

void initialize(amrex::MultiFab& phi, const amrex::Geometry& geom) {
    const auto dx = geom.CellSizeArray();
    const auto lo = geom.ProbLoArray();
    for (amrex::MFIter mfi(phi); mfi.isValid(); ++mfi) {
        auto const& a = phi.array(mfi);
        amrex::ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE(int i, int j, int k) {
            const amrex::Real x = lo[0] + (i + 0.5) * dx[0] - 0.5;
            const amrex::Real y = lo[1] + (j + 0.5) * dx[1] - 0.5;
            const amrex::Real z = lo[2] + (k + 0.5) * dx[2] - 0.5;
            a(i, j, k) = std::exp(-(x * x + y * y + z * z) / 0.01);
        });
    }
}

void advance(amrex::MultiFab& phi, const amrex::Geometry& geom, amrex::Real dt) {
    phi.FillBoundary(geom.periodicity());  // halo exchange (MPI)
    amrex::MultiFab old(phi.boxArray(), phi.DistributionMap(), 1, phi.nGrow());
    amrex::MultiFab::Copy(old, phi, 0, 0, 1, phi.nGrow());

    const auto dx = geom.CellSizeArray();
    const amrex::Real cx = dt / (dx[0] * dx[0]);
    const amrex::Real cy = dt / (dx[1] * dx[1]);
    const amrex::Real cz = dt / (dx[2] * dx[2]);
    for (amrex::MFIter mfi(phi); mfi.isValid(); ++mfi) {
        auto const& o = old.const_array(mfi);
        auto const& n = phi.array(mfi);
        amrex::ParallelFor(mfi.validbox(), [=] AMREX_GPU_DEVICE(int i, int j, int k) {
            n(i, j, k) = o(i, j, k)
                       + cx * (o(i + 1, j, k) - 2.0 * o(i, j, k) + o(i - 1, j, k))
                       + cy * (o(i, j + 1, k) - 2.0 * o(i, j, k) + o(i, j - 1, k))
                       + cz * (o(i, j, k + 1) - 2.0 * o(i, j, k) + o(i, j, k - 1));
        });
    }
}

amrex::Real stable_dt(const amrex::Geometry& geom) {
    const auto dx = geom.CellSizeArray();
    const amrex::Real h = std::min({dx[0], dx[1], dx[2]});
    return 0.9 * h * h / (2.0 * AMREX_SPACEDIM);
}

}  // namespace heat
