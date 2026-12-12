"""Run the monitor, catalogue and report sequentially with one per-run cache."""
import catalog
import monitor
import updates


def main():
    prefetched = {}
    if monitor.main(prefetched):
        products, manual = catalog.build_catalog(publish=False, prefetched=prefetched)
        updates.publish(products, manual)


if __name__ == "__main__":
    main()
