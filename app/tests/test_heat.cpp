#include "heat.H"

#include <AMReX.H>
#include <gtest/gtest.h>

#include <cmath>

namespace {

struct Problem {
    heat::Grid grid = heat::make_grid(32, 16);
    amrex::MultiFab phi{grid.ba, grid.dm, 1, 1};
    Problem() { heat::initialize(phi, grid.geom); }
};

TEST(Heat, StableTimeStepIsPositive) {
    Problem p;
    EXPECT_GT(heat::stable_dt(p.grid.geom), 0.0);
}

TEST(Heat, DiffusionConservesTheTotal) {
    Problem p;
    const amrex::Real before = p.phi.sum();
    for (int step = 0; step < 10; ++step) heat::advance(p.phi, p.grid.geom, heat::stable_dt(p.grid.geom));
    EXPECT_NEAR(p.phi.sum(), before, 1e-10 * std::abs(before));
}

TEST(Heat, DiffusionLowersThePeak) {
    Problem p;
    amrex::Real peak = p.phi.max(0);
    for (int step = 0; step < 10; ++step) {
        heat::advance(p.phi, p.grid.geom, heat::stable_dt(p.grid.geom));
        const amrex::Real next = p.phi.max(0);
        EXPECT_LT(next, peak);
        peak = next;
    }
}

}  // namespace

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    amrex::Initialize(argc, argv);
    const int result = RUN_ALL_TESTS();
    amrex::Finalize();
    return result;
}
