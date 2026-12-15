// Runs a few diffusion steps in parallel, checks conservation, and writes the
// peak-value history with HDF5. Prints the versions of the stack it runs on.
#include "heat.H"

#include <AMReX.H>
#include <AMReX_ParallelDescriptor.H>
#include <AMReX_Print.H>
#include <hdf5.h>
#include <mpi.h>

#include <cmath>
#include <vector>

namespace {

void write_history(const char* filename, const std::vector<double>& values) {
    hid_t file = H5Fcreate(filename, H5F_ACC_TRUNC, H5P_DEFAULT, H5P_DEFAULT);
    hsize_t dims[1] = {values.size()};
    hid_t space = H5Screate_simple(1, dims, nullptr);
    hid_t dset = H5Dcreate2(file, "max_phi", H5T_NATIVE_DOUBLE, space,
                            H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    H5Dwrite(dset, H5T_NATIVE_DOUBLE, H5S_ALL, H5S_ALL, H5P_DEFAULT, values.data());
    H5Dclose(dset);
    H5Sclose(space);
    H5Fclose(file);
}

}  // namespace

int main(int argc, char* argv[]) {
    amrex::Initialize(argc, argv);
    bool conserved = false;
    {
        char mpi_version[MPI_MAX_LIBRARY_VERSION_STRING];
        int len = 0;
        MPI_Get_library_version(mpi_version, &len);
        unsigned h5_major, h5_minor, h5_release;
        H5get_libversion(&h5_major, &h5_minor, &h5_release);
        amrex::Print() << "AMReX " << amrex::Version() << " | HDF5 " << h5_major << "."
                       << h5_minor << "." << h5_release << " | " << mpi_version << "\n";

        auto grid = heat::make_grid(64, 32);
        amrex::MultiFab phi(grid.ba, grid.dm, 1, 1);
        heat::initialize(phi, grid.geom);

        const amrex::Real total0 = phi.sum();
        const amrex::Real dt = heat::stable_dt(grid.geom);
        std::vector<double> history{phi.max(0)};
        for (int step = 0; step < 20; ++step) {
            heat::advance(phi, grid.geom, dt);
            history.push_back(phi.max(0));
        }
        const amrex::Real total = phi.sum();
        conserved = std::abs(total - total0) <= 1e-10 * std::abs(total0);

        amrex::Print() << "ranks=" << amrex::ParallelDescriptor::NProcs()
                       << " boxes=" << grid.ba.size() << " sum(t0)=" << total0
                       << " sum(t)=" << total << " max(t0)=" << history.front()
                       << " max(t)=" << history.back()
                       << (conserved ? "  [conserved]" : "  [NOT conserved]") << "\n";

        if (amrex::ParallelDescriptor::IOProcessor()) {
            write_history("heat_history.h5", history);
        }
    }
    amrex::Finalize();
    return conserved ? 0 : 1;
}
